"""Read-only status of the experimental per-user ERP360 unit."""
import json
import subprocess
import os

def status(run=subprocess.run):
    try:
        result=run(["systemctl","--user","show","erp360-local.service","--property=LoadState,ActiveState,SubState,MainPID"],capture_output=True,text=True,timeout=5)
        if result.returncode:
            return {"available":False,"state":"unavailable"}
        fields=dict(line.split("=",1) for line in result.stdout.splitlines() if "=" in line)
        return {"available":fields.get("LoadState")=="loaded","state":fields.get("ActiveState","unknown"),"substate":fields.get("SubState","unknown"),"pid":int(fields.get("MainPID","0")),"http_verified":False}
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return {"available":False,"state":"unavailable"}

if __name__=="__main__":
    if os.getuid()==0:
        raise SystemExit("Ejecutar como usuario normal")
    print(json.dumps(status()))
