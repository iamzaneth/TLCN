"""Resolve a pinned local Spark image to a DockerOperator-compatible alias."""
import re
import subprocess


def task_image_alias(reference):
    image_id=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',reference],text=True).strip()
    if not re.fullmatch('sha256:[0-9a-f]{64}',image_id):raise ValueError('Invalid local image identity')
    alias='aq-legacy-spark:'+image_id.split(':')[1]
    found=subprocess.run(['docker','image','inspect','--format','{{.Id}}',alias],text=True,capture_output=True)
    if found.returncode==0:
        if found.stdout.strip()!=image_id:raise ValueError('Acceptance image alias points to another image; refusing overwrite')
    else:
        subprocess.run(['docker','image','tag',image_id,alias],check=True)
    return alias,image_id
