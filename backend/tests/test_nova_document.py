"""
Test script to debug Nova document understanding issues.
Run with: python -m tests.test_nova_document
"""

import boto3
import json
import os
from botocore.config import Config

# Configuration
MODEL_ID = "us.amazon.nova-2-lite-v1:0"
REGION = "us-west-2"
S3_URI = "s3://your-bucket/path/to/test-document.pdf"


def test_document_with_s3():
    """Test document understanding with S3 URI."""
    print(f"\n{'='*60}")
    print("Testing Nova Document Understanding with S3 URI")
    print(f"{'='*60}")
    print(f"Model: {MODEL_ID}")
    print(f"S3 URI: {S3_URI}")
    
    boto_config = Config(
        read_timeout=300,
        connect_timeout=60,
        retries={"max_attempts": 3, "mode": "adaptive"},
    )
    
    client = boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        config=boto_config,
    )
    
    # Test 1: Basic document with S3 URI
    print("\n--- Test 1: Basic S3 URI ---")
    request = {
        "modelId": MODEL_ID,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "document": {
                            "format": "pdf",
                            "name": "test_document",
                            "source": {
                                "s3Location": {
                                    "uri": S3_URI
                                }
                            }
                        }
                    },
                    {
                        "text": "What is this document about?"
                    }
                ]
            }
        ],
        "inferenceConfig": {
            "temperature": 0.7,
            "maxTokens": 1024,
        },
    }
    
    print(f"Request:\n{json.dumps(request, indent=2)}")
    
    try:
        response = client.converse_stream(**request)
        print("\nResponse received!")
        
        stream = response.get("stream")
        if stream:
            full_response = ""
            for event in stream:
                if "contentBlockDelta" in event:
                    delta = event["contentBlockDelta"]["delta"]
                    if "text" in delta:
                        full_response += delta["text"]
                        print(delta["text"], end="", flush=True)
            print(f"\n\nFull response length: {len(full_response)}")
        
    except Exception as e:
        print(f"\nError: {type(e).__name__}: {e}")
        
        # Try to get more details
        if hasattr(e, 'response'):
            print(f"Response: {e.response}")


def test_document_with_bytes():
    """Test document understanding by downloading from S3 first."""
    print(f"\n{'='*60}")
    print("Testing Nova Document Understanding with Bytes")
    print(f"{'='*60}")
    
    boto_config = Config(
        read_timeout=300,
        connect_timeout=60,
        retries={"max_attempts": 3, "mode": "adaptive"},
    )
    
    # Download from S3 first
    s3_client = boto3.client("s3", region_name=REGION)
    
    # Parse S3 URI
    parts = S3_URI[5:].split("/", 1)
    bucket = parts[0]
    key = parts[1]
    
    print(f"Downloading from S3: bucket={bucket}, key={key}")
    
    try:
        response = s3_client.get_object(Bucket=bucket, Key=key)
        file_bytes = response["Body"].read()
        print(f"Downloaded {len(file_bytes)} bytes")
        
        # Now test with bytes
        client = boto3.client(
            "bedrock-runtime",
            region_name=REGION,
            config=boto_config,
        )
        
        request = {
            "modelId": MODEL_ID,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "document": {
                                "format": "pdf",
                                "name": "test_document",
                                "source": {
                                    "bytes": file_bytes
                                }
                            }
                        },
                        {
                            "text": "What is this document about?"
                        }
                    ]
                }
            ],
            "inferenceConfig": {
                "temperature": 0.7,
                "maxTokens": 1024,
            },
        }
        
        print(f"\nSending request with {len(file_bytes)} bytes...")
        
        response = client.converse_stream(**request)
        print("Response received!")
        
        stream = response.get("stream")
        if stream:
            full_response = ""
            for event in stream:
                if "contentBlockDelta" in event:
                    delta = event["contentBlockDelta"]["delta"]
                    if "text" in delta:
                        full_response += delta["text"]
                        print(delta["text"], end="", flush=True)
            print(f"\n\nFull response length: {len(full_response)}")
            
    except Exception as e:
        print(f"\nError: {type(e).__name__}: {e}")


def test_simple_text():
    """Test simple text to verify model access."""
    print(f"\n{'='*60}")
    print("Testing Nova with Simple Text (no document)")
    print(f"{'='*60}")
    
    boto_config = Config(
        read_timeout=300,
        connect_timeout=60,
    )
    
    client = boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        config=boto_config,
    )
    
    request = {
        "modelId": MODEL_ID,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"text": "Hello, can you tell me what 2+2 equals?"}
                ]
            }
        ],
        "inferenceConfig": {
            "temperature": 0.7,
            "maxTokens": 100,
        },
    }
    
    try:
        response = client.converse_stream(**request)
        print("Response received!")
        
        stream = response.get("stream")
        if stream:
            for event in stream:
                if "contentBlockDelta" in event:
                    delta = event["contentBlockDelta"]["delta"]
                    if "text" in delta:
                        print(delta["text"], end="", flush=True)
            print()
            
    except Exception as e:
        print(f"\nError: {type(e).__name__}: {e}")


if __name__ == "__main__":
    # First test simple text to verify model access
    test_simple_text()
    
    # Then test with bytes (download from S3 first)
    test_document_with_bytes()
    
    # Finally test with S3 URI directly
    test_document_with_s3()
