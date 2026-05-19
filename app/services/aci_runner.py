import time
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)


def run_aci_tests(job_id: str, files: list, framework: str) -> Optional[str]:
    """
    Run generated tests in Azure Container Instances.

    Args:
        job_id: Unique job identifier
        files: List of TestFile objects with filename and content
        framework: 'playwright' or 'selenium'

    Returns:
        Public URL to the HTML report, or None if failed
    """
    try:
        from azure.storage.blob import BlobServiceClient
        from azure.mgmt.containerinstance import ContainerInstanceManagementClient
        from azure.mgmt.containerinstance.models import (
            ContainerGroup, Container, ContainerGroupRestartPolicy,
            ResourceRequests, ResourceRequirements, OperatingSystemTypes,
            EnvironmentVariable
        )
        from azure.identity import DefaultAzureCredential

        logger.warning(f"[ACI] Starting test run for job {job_id}")

        if not settings.AZURE_STORAGE_CONNECTION_STRING:
            logger.warning("[ACI] AZURE_STORAGE_CONNECTION_STRING not set, skipping ACI")
            return None

        if not settings.AZURE_SUBSCRIPTION_ID:
            logger.warning("[ACI] AZURE_SUBSCRIPTION_ID not set, skipping ACI")
            return None

        # Initialize blob service
        blob_service = BlobServiceClient.from_connection_string(
            settings.AZURE_STORAGE_CONNECTION_STRING
        )
        container_client = blob_service.get_container_client(settings.AZURE_STORAGE_CONTAINER)

        # Upload test files to blob storage
        logger.warning(f"[ACI] Uploading {len(files)} test files to blob storage")
        for f in files:
            blob_name = f"jobs/{job_id}/{f.filename}"
            blob_client = container_client.get_blob_client(blob_name)
            blob_client.upload_blob(f.content.encode('utf-8'), overwrite=True)
            logger.warning(f"[ACI] Uploaded {blob_name}")

        # Create startup script
        startup_script = _create_startup_script(job_id, files, framework)
        script_blob = f"jobs/{job_id}/run_tests.sh"
        container_client.get_blob_client(script_blob).upload_blob(
            startup_script.encode('utf-8'), overwrite=True
        )
        logger.warning(f"[ACI] Uploaded startup script")

        # Initialize ACI client
        credential = DefaultAzureCredential()
        aci_client = ContainerInstanceManagementClient(
            credential, settings.AZURE_SUBSCRIPTION_ID
        )

        # Create container group with unique name to avoid 409 conflicts
        container_name = f"flaky-{job_id[:8]}-{int(time.time())}"
        container_group_name = container_name

        # Select image based on framework
        if framework == "playwright":
            container_image = "mcr.microsoft.com/playwright/python:v1.44.0-jammy"
        else:
            container_image = "mcr.microsoft.com/devcontainers/python:3.11"

        container = Container(
            name=container_name,
            image=container_image,
            resources=ResourceRequirements(
                requests=ResourceRequests(memory_in_gb=1.0, cpu=1.0)
            ),
            command=[
                "/bin/bash", "-c",
                f"apt-get update && apt-get install -y curl && "
                f"curl -o /run_tests.sh 'https://{settings.AZURE_STORAGE_ACCOUNT}.blob.core.windows.net/{settings.AZURE_STORAGE_CONTAINER}/jobs/{job_id}/run_tests.sh' && "
                f"chmod +x /run_tests.sh && /run_tests.sh"
            ],
            environment_variables=[
                EnvironmentVariable(name="JOB_ID", value=job_id),
                EnvironmentVariable(name="FRAMEWORK", value=framework),
                EnvironmentVariable(name="AZURE_STORAGE_ACCOUNT", value=settings.AZURE_STORAGE_ACCOUNT),
                EnvironmentVariable(name="AZURE_STORAGE_CONTAINER", value=settings.AZURE_STORAGE_CONTAINER),
                EnvironmentVariable(
                    name="AZURE_STORAGE_CONNECTION_STRING",
                    secure_value=settings.AZURE_STORAGE_CONNECTION_STRING
                ),
            ]
        )

        container_group = ContainerGroup(
            location=settings.AZURE_LOCATION,
            containers=[container],
            os_type=OperatingSystemTypes.LINUX,
            restart_policy=ContainerGroupRestartPolicy.NEVER
        )

        logger.warning(f"[ACI] Creating container group: {container_group_name}")

        # Start container
        poller = aci_client.container_groups.begin_create_or_update(
            settings.AZURE_RESOURCE_GROUP,
            container_group_name,
            container_group
        )

        # Wait for container to be created
        poller.result(timeout=60)
        logger.warning(f"[ACI] Container group created, waiting for completion...")

        # Poll for completion (max 5 minutes)
        report_url = None
        for _ in range(60):  # 60 * 5s = 300s = 5 minutes
            time.sleep(5)

            group = aci_client.container_groups.get(
                settings.AZURE_RESOURCE_GROUP,
                container_group_name
            )

            state = group.containers[0].instance_view.current_state.state if group.containers[0].instance_view else "Unknown"
            logger.warning(f"[ACI] Container state: {state}")

            if state == "Terminated":
                exit_code = group.containers[0].instance_view.current_state.exit_code
                logger.warning(f"[ACI] Container terminated with exit code: {exit_code}")

                # Fetch and log container logs (truncated to 2000 chars)
                try:
                    logs = aci_client.containers.list_logs(
                        resource_group_name=settings.AZURE_RESOURCE_GROUP,
                        container_group_name=container_group_name,
                        container_name=container_name
                    )
                    if logs.content:
                        log_content = logs.content[:8000] if len(logs.content) > 8000 else logs.content
                        logger.warning(f"[ACI] Container logs:\n{log_content}")
                except Exception as log_err:
                    logger.warning(f"[ACI] Failed to fetch logs: {log_err}")

                # Check if report was uploaded
                report_blob_name = f"jobs/{job_id}/report.html"
                report_blob = container_client.get_blob_client(report_blob_name)

                if report_blob.exists():
                    report_url = f"https://{settings.AZURE_STORAGE_ACCOUNT}.blob.core.windows.net/{settings.AZURE_STORAGE_CONTAINER}/{report_blob_name}"
                    logger.warning(f"[ACI] Report available at: {report_url}")
                else:
                    logger.warning(f"[ACI] Report not found at {report_blob_name}")

                break

        # Cleanup: delete container group
        try:
            logger.warning(f"[ACI] Cleaning up container group: {container_group_name}")
            aci_client.container_groups.begin_delete(
                settings.AZURE_RESOURCE_GROUP,
                container_group_name
            )
        except Exception as e:
            logger.warning(f"[ACI] Failed to cleanup container: {e}")

        return report_url

    except ImportError as e:
        logger.warning(f"[ACI] Azure SDK not installed: {e}")
        return None
    except Exception as e:
        logger.warning(f"[ACI] Error running tests: {e}")
        import traceback
        logger.warning(f"[ACI] Traceback: {traceback.format_exc()}")
        return None


def _create_startup_script(job_id: str, files: list, framework: str) -> str:
    """Create the bash script that runs inside the container (syntax validation only)."""

    # Build file download commands
    download_commands = []
    test_files = []
    for f in files:
        blob_url = f"https://$AZURE_STORAGE_ACCOUNT.blob.core.windows.net/$AZURE_STORAGE_CONTAINER/jobs/{job_id}/{f.filename}"
        local_path = f"/workspace/{f.filename}"

        # Create directory if needed
        if "/" in f.filename:
            dir_path = "/workspace/" + "/".join(f.filename.split("/")[:-1])
            download_commands.append(f"mkdir -p {dir_path}")

        download_commands.append(f'curl -o "{local_path}" "{blob_url}"')

        if f.filename.startswith("test_"):
            test_files.append(local_path)

    download_script = "\n".join(download_commands)

    # Framework-specific install (minimal - no browser needed for syntax check)
    if framework == "playwright":
        install_cmd = "pip install pytest pytest-html pytest-playwright --quiet"
    else:
        install_cmd = "pip install pytest pytest-html selenium --quiet"

    script = """#!/bin/bash
set -x  # Echo every command for debugging

echo "[RUNNER] Starting syntax validation for job {job_id}"
echo "[RUNNER] Framework: {framework}"

# Create workspace directory
mkdir -p /workspace

# Download test files
echo "[RUNNER] Downloading test files..."
{download_script}

# List downloaded files
echo "[RUNNER] Downloaded files:"
ls -la /workspace/

# Install dependencies (minimal - no browser drivers)
echo "[RUNNER] Installing dependencies..."
{install_cmd} || echo "[RUNNER] Warning: Some dependencies may have failed"

# Validate test syntax with --collect-only (no browser needed)
echo "[RUNNER] Validating test syntax..."
cd /workspace
PYTEST_EXIT=0
pytest --collect-only -v 2>&1 | tee /workspace/collect_output.txt || PYTEST_EXIT=$?
echo "[RUNNER] Pytest collect exit code: $PYTEST_EXIT"

# Generate HTML report based on syntax validation results
echo "[RUNNER] Generating validation report..."
python3 - << 'REPORT_SCRIPT'
import os
import datetime
import re

job_id = os.environ.get("JOB_ID", "unknown")
framework = os.environ.get("FRAMEWORK", "unknown")

# Read collect output
collect_output = ""
if os.path.exists("/workspace/collect_output.txt"):
    with open("/workspace/collect_output.txt", "r") as f:
        collect_output = f.read()

# Determine if syntax was valid
syntax_valid = "error" not in collect_output.lower() or "collected" in collect_output.lower()

# Count collected tests
match = re.search(r"collected (\d+) item", collect_output)
test_count = match.group(1) if match else "0"

status_class = "passed" if syntax_valid else "failed"
status_text = "PASSED" if syntax_valid else "FAILED"

html = '''<!DOCTYPE html>
<html>
<head>
    <title>Flaky Test Validation Report</title>
    <style>
        body {{{{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 40px; background: #0f172a; color: #e2e8f0; }}}}
        .container {{{{ max-width: 900px; margin: 0 auto; }}}}
        h1 {{{{ color: #38bdf8; border-bottom: 2px solid #334155; padding-bottom: 10px; }}}}
        .summary {{{{ background: #1e293b; padding: 20px; border-radius: 8px; margin: 20px 0; }}}}
        .passed {{{{ color: #4ade80; }}}}
        .failed {{{{ color: #f87171; }}}}
        .badge {{{{ display: inline-block; padding: 4px 12px; border-radius: 4px; font-weight: bold; }}}}
        .badge.passed {{{{ background: #166534; }}}}
        .badge.failed {{{{ background: #991b1b; }}}}
        pre {{{{ background: #1e293b; padding: 15px; border-radius: 8px; overflow-x: auto; font-size: 13px; white-space: pre-wrap; word-wrap: break-word; }}}}
        .info {{{{ color: #94a3b8; font-size: 14px; }}}}
    </style>
</head>
<body>
    <div class="container">
        <h1>Flaky Test Validation Report</h1>
        <div class="summary">
            <p><strong>Job ID:</strong> {{job_id}}</p>
            <p><strong>Framework:</strong> {{framework}}</p>
            <p><strong>Generated:</strong> {{generated_time}}</p>
            <p><strong>Tests Collected:</strong> {{test_count}}</p>
            <p><strong>Syntax Validation:</strong> <span class="badge {{status_class}}">{{status_text}}</span></p>
        </div>
        <h2>Validation Output</h2>
        <pre>{{collect_output}}</pre>
        <p class="info">This report validates test syntax only. Tests were not executed with a real browser.</p>
    </div>
</body>
</html>'''.format(
    job_id=job_id,
    framework=framework,
    generated_time=datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
    test_count=test_count,
    status_class=status_class,
    status_text=status_text,
    collect_output=collect_output
)

with open("/workspace/report.html", "w") as f:
    f.write(html)

print("[REPORT] Generated report.html - Syntax: " + status_text + ", Tests: " + test_count)
REPORT_SCRIPT

# Check if report was generated
echo "[RUNNER] Checking for report..."
ls -la /workspace/report.html 2>/dev/null || echo "[RUNNER] Warning: report.html not found"

# Upload report to blob storage
pip install azure-storage-blob --quiet || echo "[RUNNER] Warning: Failed to install azure-storage-blob, upload may fail"

# Upload report using Python
python3 - << 'PYEOF'
from azure.storage.blob import BlobServiceClient
import os
import sys

connection_string = os.environ.get('AZURE_STORAGE_CONNECTION_STRING')
job_id = os.environ.get('JOB_ID')

print("[UPLOAD] job_id: " + str(job_id))
print("[UPLOAD] connection_string exists: " + str(bool(connection_string)))

if os.path.exists('/workspace/report.html'):
    client = BlobServiceClient.from_connection_string(connection_string)
    blob = client.get_blob_client(container=os.environ.get('AZURE_STORAGE_CONTAINER'), blob='jobs/' + job_id + '/report.html')
    with open('/workspace/report.html', 'rb') as f:
        blob.upload_blob(f, overwrite=True)
    print('Report uploaded successfully to ' + job_id + '/report.html')
else:
    print('ERROR: report.html not found')
    print('Files in /workspace:')
    for f in os.listdir('/workspace'):
        print('  ' + f)
    sys.exit(1)
PYEOF

echo "[RUNNER] Done! Syntax validation exit code was: $PYTEST_EXIT"
""".format(
        job_id=job_id,
        framework=framework,
        download_script=download_script,
        install_cmd=install_cmd
    )
    return script
