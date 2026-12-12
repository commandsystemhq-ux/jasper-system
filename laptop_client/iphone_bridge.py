"""
JASPER iPhone & Iron-Gate Approval Bridge
- يستقبل أوامر من Apple Shortcuts على الآيفون (محمي بـ X-JASPER-PIN)
- يدير طلبات الموافقة على الأوامر الحساسة (موافق / مرفوض) من الموبايل
"""
import os, uuid
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="JASPER iPhone Bridge")
JASPER_PIN = os.getenv("JASPER_IPHONE_PIN", "change-me-pin")
PENDING_APPROVALS = {}

class ShortcutCommand(BaseModel):
    command: str
    sensitive: bool = False

def _check_pin(pin: str):
    if pin != JASPER_PIN:
        raise HTTPException(status_code=401, detail="PIN غير صحيح!")

@app.get("/health")
def health():
    return {"status": "online", "service": "JASPER iPhone Bridge"}

@app.post("/iphone/ask")
def iphone_ask(body: ShortcutCommand, x_jasper_pin: str = Header(...)):
    _check_pin(x_jasper_pin)
    if body.sensitive:
        req_id = str(uuid.uuid4())[:8]
        PENDING_APPROVALS[req_id] = {"command": body.command, "status": "waiting"}
        return {"status": "approval_required", "request_id": req_id, "approve_url": f"/iphone/approve/{req_id}"}
    return {"status": "queued", "command": body.command}

@app.post("/iphone/approve/{req_id}")
def approve_action(req_id: str, decision: str = "approve", x_jasper_pin: str = Header(...)):
    _check_pin(x_jasper_pin)
    if req_id not in PENDING_APPROVALS:
        raise HTTPException(status_code=404, detail="الطلب غير موجود")
    PENDING_APPROVALS[req_id]["status"] = "approved" if decision == "approve" else "rejected"
    return PENDING_APPROVALS[req_id]
