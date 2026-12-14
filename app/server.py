"""Zero-dependency HTTP server, following the original sandbox's stdlib style."""

from __future__ import annotations
import argparse, json, mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from app.agentarts.client import AgentArtsClient, AgentArtsError
from app.store import CURRICULUM, graph_for_student, init_db, session_report, start_session, submit_answer

ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/"app"/"static"

def json_bytes(obj): return json.dumps(obj,ensure_ascii=False).encode("utf-8")

class Handler(BaseHTTPRequestHandler):
    server_version="LearningDemo/0.1"
    def log_message(self, fmt, *args): print(f"[web] {self.address_string()} {fmt % args}")
    def send_json(self,obj,status=200):
        body=json_bytes(obj); self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(body)
    def read_json(self):
        size=int(self.headers.get("Content-Length","0")); raw=self.rfile.read(size)
        return json.loads(raw.decode("utf-8")) if raw else {}
    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/api/bootstrap":
            client=AgentArtsClient(); return self.send_json({"curriculum":CURRICULUM,"graph":graph_for_student(),"agentarts":{"mode":client.mode,"configured":client.is_live}})
        if path.startswith("/api/sessions/") and path.endswith("/report"):
            sid=path.split("/")[3]
            try: return self.send_json(session_report(sid))
            except ValueError as exc: return self.send_json({"error":str(exc)},404)
        return self.serve_static(path)
    def do_POST(self):
        path=urlparse(self.path).path
        try: data=self.read_json()
        except (json.JSONDecodeError,UnicodeDecodeError): return self.send_json({"error":"invalid JSON"},400)
        try:
            if path=="/api/sessions": return self.send_json(start_session(data.get("student_id","demo-student"),data.get("max_questions",10)),201)
            if path.startswith("/api/sessions/") and path.endswith("/answer"):
                sid=path.split("/")[3]; return self.send_json(submit_answer(sid,data.get("question_id",""),data.get("answer","")))
            if path=="/api/agent/diagnose":
                report=session_report(data.get("session_id","")); client=AgentArtsClient()
                return self.send_json(client.invoke(query="请生成简洁、可解释的学习诊断。",task="diagnosis",context={"weak_points":report["weak_points"],"accuracy":report["accuracy"]},session_id=data.get("session_id")))
            if path=="/api/agent/chat":
                client=AgentArtsClient(); query=str(data.get("query","")).strip()
                if not query: return self.send_json({"error":"query is required"},400)
                return self.send_json(client.invoke(query=query,task="knowledge_qa",context={"course":"人教版九年级上册数学","chapter":"第二十一章 一元二次方程"}))
        except ValueError as exc: return self.send_json({"error":str(exc)},400)
        except AgentArtsError as exc: return self.send_json({"error":str(exc)},502)
        return self.send_json({"error":"not found"},404)
    def serve_static(self,path):
        names={"/":"index.html","/index.html":"index.html","/app.js":"app.js","/styles.css":"styles.css"}
        name=names.get(path)
        if not name: return self.send_json({"error":"not found"},404)
        file=STATIC/name; body=file.read_bytes(); mime=mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        self.send_response(200); self.send_header("Content-Type",mime+("; charset=utf-8" if mime.startswith("text/") or mime=="application/javascript" else "")); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--host",default="127.0.0.1"); parser.add_argument("--port",type=int,default=7901); args=parser.parse_args()
    init_db(); server=ThreadingHTTPServer((args.host,args.port),Handler); print(f"Learning demo: http://{args.host}:{args.port}"); server.serve_forever()

if __name__=="__main__": main()
