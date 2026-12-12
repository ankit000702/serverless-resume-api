import json
import os
import logging
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TABLE_NAME = os.environ["RESUME_TABLE"]
DATA_FILE = os.path.join(os.path.dirname(__file__), "resume.json")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)

ALLOWED_SECTIONS = {"personal", "experience", "education", "skills"}


def load_seed_data():
    """Load the bundled JSON resume into DynamoDB once, if the table is empty."""
    response = table.get_item(Key={"PK": "RESUME", "SK": "personal"})
    if "Item" in response:
        return

    with open(DATA_FILE, "r", encoding="utf-8") as file:
        resume = json.load(file)

    with table.batch_writer() as batch:
        for section, content in resume.items():
            batch.put_item(Item={
                "PK": "RESUME",
                "SK": section,
                "data": content
            })
    logger.info("Loaded initial resume data from resume.json into DynamoDB")


def decimal_to_number(value):
    if isinstance(value, list):
        return [decimal_to_number(item) for item in value]
    if isinstance(value, dict):
        return {key: decimal_to_number(item) for key, item in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    return value


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,X-Api-Key",
            "Access-Control-Allow-Methods": "GET,OPTIONS"
        },
        "body": json.dumps(body, default=str)
    }


def lambda_handler(event, context):
    try:
        load_seed_data()

        path = event.get("path", "/resume")
        section = path.rstrip("/").split("/")[-1]

        if section in ("", "resume"):
            result = table.query(
                KeyConditionExpression=Key("PK").eq("RESUME")
            )
            data = {
                item["SK"]: decimal_to_number(item["data"])
                for item in result.get("Items", [])
            }
            return response(200, {"success": True, "resume": data})

        if section not in ALLOWED_SECTIONS:
            return response(404, {
                "success": False,
                "message": "Endpoint not found",
                "available_endpoints": [
                    "/resume",
                    "/resume/personal",
                    "/resume/experience",
                    "/resume/education",
                    "/resume/skills"
                ]
            })

        result = table.get_item(Key={"PK": "RESUME", "SK": section})
        item = result.get("Item")
        if not item:
            return response(404, {"success": False, "message": "Resume section not found"})

        return response(200, {
            "success": True,
            "section": section,
            "data": decimal_to_number(item["data"])
        })

    except Exception:
        logger.exception("Failed to process resume API request")
        return response(500, {
            "success": False,
            "message": "Internal server error"
        })
