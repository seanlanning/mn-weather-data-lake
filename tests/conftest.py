import importlib.util
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
os.environ.update(AWS_DEFAULT_REGION="us-east-1", AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test",
                  LAKE_BUCKET="test-lake", GLUE_DATABASE="mn_weather", ATHENA_WORKGROUP="mn_weather")


def load(name):
    """Each Lambda has its own handler.py, so import them under distinct names."""
    spec = importlib.util.spec_from_file_location(f"{name}_handler", ROOT / "src" / name / "handler.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def aws():
    with mock_aws():
        boto3.client("s3").create_bucket(Bucket="test-lake")
        yield
