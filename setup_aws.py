"""AWS Context の検証に使う S3 / Glue / IAM / knowledge base を作る。

AWS_PROFILE=... mise exec -- python setup_aws.py {base|sync|status}
"""

import contextlib
import json
import sys
import time
from pathlib import Path

import boto3

REGION = "us-east-1"
BUCKET = "your-aws-context-glossary-use1"
DATABASE = "aws_context_demo"
KB_NAME = "aws-context-glossary-kb"
HERE = Path(__file__).parent
STATE = HERE / ".state.json"

session = boto3.Session(region_name=REGION)
account = session.client("sts").get_caller_identity()["Account"]
s3 = session.client("s3")
glue = session.client("glue")
iam = session.client("iam")
bedrock = session.client("bedrock-agent")

# 列名と型（説明は付けない）
COLUMNS = {
    "customers": "customer_id:string customer_name:string region:string customer_type:string signup_date:date",
    "orders": "order_id:string customer_id:string order_date:date amount:bigint discount_amount:bigint"
    " order_status:string sales_channel:string",
}
PARQUET = "org.apache.hadoop.hive.ql.io.parquet"


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=2))


def put_role(name: str, source_arn: dict, statements: list) -> str:
    """bedrock.amazonaws.com が引き受けるロールを作り、インラインポリシーを付ける。"""
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "bedrock.amazonaws.com"},
                "Action": "sts:AssumeRole",
                "Condition": {"StringEquals": {"aws:SourceAccount": account}, **source_arn},
            }
        ],
    }
    try:
        arn = iam.create_role(RoleName=name, AssumeRolePolicyDocument=json.dumps(trust))["Role"]["Arn"]
    except iam.exceptions.EntityAlreadyExistsException:
        iam.update_assume_role_policy(RoleName=name, PolicyDocument=json.dumps(trust))
        arn = iam.get_role(RoleName=name)["Role"]["Arn"]
    policy = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", **s} for s in statements]}
    iam.put_role_policy(RoleName=name, PolicyName="inline", PolicyDocument=json.dumps(policy))
    return arn


def base() -> None:
    state = load_state()

    # S3: データ（Parquet）と業務定義の Markdown
    with contextlib.suppress(s3.exceptions.BucketAlreadyOwnedByYou):
        s3.create_bucket(Bucket=BUCKET)
    for t in COLUMNS:
        s3.upload_file(str(HERE / "data" / t / f"{t}.parquet"), BUCKET, f"data/{t}/{t}.parquet")
    s3.upload_file(
        str(HERE / "docs" / "sales-glossary.md"),
        BUCKET,
        "docs/sales-glossary.md",
        ExtraArgs={"ContentType": "text/markdown"},
    )

    # Glue: データベースとテーブル（列の説明は付けない）
    with contextlib.suppress(glue.exceptions.AlreadyExistsException):
        glue.create_database(DatabaseInput={"Name": DATABASE})
    for t, cols in COLUMNS.items():
        table_input = {
            "Name": t,
            "TableType": "EXTERNAL_TABLE",
            "Parameters": {"classification": "parquet"},
            "StorageDescriptor": {
                "Columns": [dict(zip(["Name", "Type"], c.split(":"), strict=True)) for c in cols.split()],
                "Location": f"s3://{BUCKET}/data/{t}/",
                "InputFormat": f"{PARQUET}.MapredParquetInputFormat",
                "OutputFormat": f"{PARQUET}.MapredParquetOutputFormat",
                "SerdeInfo": {"SerializationLibrary": f"{PARQUET}.serde.ParquetHiveSerDe"},
            },
        }
        try:
            glue.create_table(DatabaseName=DATABASE, TableInput=table_input)
        except glue.exceptions.AlreadyExistsException:
            glue.update_table(DatabaseName=DATABASE, TableInput=table_input)

    # Glue: カタログの auto-discovery（AWS Context へメタデータを送る前提）
    glue.put_catalog_discovery(Mode="OPTED_IN")
    print("catalog discovery:", glue.get_catalog_discovery()["Mode"])

    # knowledge base のサービスロール（S3 の docs/ を読む）
    kb_role_arn = put_role(
        "aws-context-glossary-kb-role",
        {"ArnLike": {"AWS:SourceArn": f"arn:aws:bedrock:{REGION}:{account}:knowledge-base/*"}},
        [
            {"Action": "s3:ListBucket", "Resource": f"arn:aws:s3:::{BUCKET}"},
            {"Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{BUCKET}/docs/*"},
        ],
    )
    time.sleep(10)  # IAM の反映待ち

    # managed knowledge base と S3 データソース
    if "kb_id" not in state:
        kb = bedrock.create_knowledge_base(
            name=KB_NAME,
            roleArn=kb_role_arn,
            knowledgeBaseConfiguration={
                "type": "MANAGED",
                "managedKnowledgeBaseConfiguration": {"embeddingModelType": "MANAGED"},
            },
        )["knowledgeBase"]
        state["kb_id"] = kb["knowledgeBaseId"]
        state["kb_arn"] = kb["knowledgeBaseArn"]
        save_state(state)
    while (st := bedrock.get_knowledge_base(knowledgeBaseId=state["kb_id"])["knowledgeBase"]["status"]) != "ACTIVE":
        print("knowledge base:", st)
        time.sleep(15)
    if "ds_id" not in state:
        ds = bedrock.create_data_source(
            knowledgeBaseId=state["kb_id"],
            name="sales-glossary-s3",
            dataSourceConfiguration={
                "type": "MANAGED_KNOWLEDGE_BASE_CONNECTOR",
                "managedKnowledgeBaseConnectorConfiguration": {
                    "connectorParameters": {
                        "type": "S3",
                        "version": "1",
                        # 今回の環境（同一アカウントのバケット）では bucketOwnerAccountId を省くと data source が FAILED になった
                        "connectionConfiguration": {"bucketName": BUCKET, "bucketOwnerAccountId": account},
                        "filterConfiguration": {"inclusionPrefixes": ["docs/"]},
                    }
                },
            },
        )["dataSource"]
        state["ds_id"] = ds["dataSourceId"]
        save_state(state)

    # AWS Context へ knowledge base の内容を送るインジェストロール
    state["ctx_kb_ingest_role_arn"] = put_role(
        "aws-context-glossary-kb-ingestion-role",
        {"ArnLike": {"aws:SourceArn": state["kb_arn"]}},
        [
            {
                "Action": "context:IngestAgentContext",
                "Resource": "*",
                "Condition": {"ArnEquals": {"context:SourceArn": state["kb_arn"]}},
            },
            {"Action": "bedrock:SendKnowledgeBaseEntities", "Resource": state["kb_arn"]},
        ],
    )
    save_state(state)
    print(json.dumps({k: v.replace(account, "<account>") for k, v in state.items()}, indent=2))


def sync() -> None:
    state = load_state()
    job = bedrock.start_ingestion_job(knowledgeBaseId=state["kb_id"], dataSourceId=state["ds_id"])["ingestionJob"]
    state["ingestion_job_id"] = job["ingestionJobId"]
    save_state(state)
    status()


def status() -> None:
    state = load_state()
    while True:
        job = bedrock.get_ingestion_job(
            knowledgeBaseId=state["kb_id"], dataSourceId=state["ds_id"], ingestionJobId=state["ingestion_job_id"]
        )["ingestionJob"]
        print(job["status"], job.get("statistics"))
        if job["status"] in ("COMPLETE", "FAILED", "STOPPED"):
            print(job.get("failureReasons"))
            return
        time.sleep(15)


if __name__ == "__main__":
    {"base": base, "sync": sync, "status": status}[sys.argv[1]]()
