"""Zero-dependency HTTP server, following the original sandbox's stdlib style."""

from __future__ import annotations
import argparse, ipaddress, json, mimetypes, os, re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from app.agentarts.client import AgentArtsClient, AgentArtsError
from app.concepts import search_concepts
from app.library import REGIONS, assign_textbooks, get_assignment, init_library_db
from app.materials import add_material, delete_material, init_materials_db, list_materials, search_materials
from app.store import CURRICULUM, graph_for_student, init_db, session_report, start_session, submit_answer
from app.textbooks import list_textbooks, render_page, search_pages, select_pages, signed_page_url, textbook_path, valid_page_signature

ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/"app"/"static"

def active_qa_mode():
    requested=os.getenv("TEXTBOOK_QA_MODE","concepts").lower()
    if requested=="vision" and not all(os.getenv(k) for k in ("AGENTARTS_VISION_ENDPOINT","AGENTARTS_VISION_API_KEY","VISION_PUBLIC_BASE_URL","VISION_IMAGE_URL_SECRET")):
        return "concepts"
    return requested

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
        parsed=urlparse(self.path); path=parsed.path
        if path=="/api/bootstrap":
            client=AgentArtsClient(); qa_mode=active_qa_mode()
            configured=client.is_live and (qa_mode!="vision" or all(os.getenv(k) for k in ("AGENTARTS_VISION_ENDPOINT","AGENTARTS_VISION_API_KEY","VISION_PUBLIC_BASE_URL","VISION_IMAGE_URL_SECRET")))
            return self.send_json({"curriculum":CURRICULUM,"graph":graph_for_student(),"textbooks":list_textbooks(),"regions":REGIONS,"agentarts":{"mode":client.mode,"qa_mode":qa_mode,"configured":configured}})
        if path=="/api/textbook-assignment":
            student_id=parse_qs(parsed.query).get("student_id",["demo-student"])[0]
            return self.send_json(get_assignment(student_id))
        book_match=re.fullmatch(r"/api/textbook-assignment/books/(grade[789]_(?:up|down))\.pdf",path)
        if book_match:
            try: local=ipaddress.ip_address(self.client_address[0]).is_loopback
            except ValueError: local=False
            if not local: return self.send_json({"error":"教材原版 PDF 仅供本机查看"},403)
            student_id=parse_qs(parsed.query).get("student_id",["demo-student"])[0]
            slug=book_match.group(1)
            if slug not in {item["slug"] for item in get_assignment(student_id)["textbooks"]}:
                return self.send_json({"error":"该教材未加入当前资料库"},404)
            try: body=textbook_path(slug).read_bytes()
            except FileNotFoundError as exc: return self.send_json({"error":str(exc)},404)
            self.send_response(200); self.send_header("Content-Type","application/pdf"); self.send_header("Content-Length",str(len(body))); self.send_header("Content-Disposition","inline"); self.send_header("Cache-Control","private, no-store"); self.end_headers(); self.wfile.write(body); return
        if path=="/api/textbooks/search":
            params=parse_qs(parsed.query); query=params.get("q",[""])[0]; slug=params.get("slug",[""])[0] or None
            try: return self.send_json({"matches":search_pages(query,slug)})
            except ValueError as exc: return self.send_json({"error":str(exc)},400)
        page_match=re.fullmatch(r"/api/textbooks/(grade[789]_(?:up|down))/pages/(\d+)\.png",path)
        if page_match:
            slug,page=page_match.group(1),int(page_match.group(2)); params=parse_qs(parsed.query)
            try: local=ipaddress.ip_address(self.client_address[0]).is_loopback
            except ValueError: local=False
            if not local and not valid_page_signature(slug,page,params.get("expires",[""])[0],params.get("sig",[""])[0]):
                return self.send_json({"error":"page link expired or invalid"},403)
            try: image=render_page(slug,page).read_bytes()
            except (ValueError,FileNotFoundError,RuntimeError) as exc: return self.send_json({"error":str(exc)},404)
            self.send_response(200); self.send_header("Content-Type","image/png"); self.send_header("Content-Length",str(len(image))); self.send_header("Cache-Control","private, max-age=300"); self.end_headers(); self.wfile.write(image); return
        if path=="/api/materials":
            student_id=parse_qs(parsed.query).get("student_id",["demo-student"])[0]
            return self.send_json({"materials":list_materials(student_id)})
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
            if path=="/api/sessions": return self.send_json(start_session(data.get("student_id","demo-student"),data.get("max_questions",18),data.get("scope","junior_all")),201)
            if path.startswith("/api/sessions/") and path.endswith("/answer"):
                sid=path.split("/")[3]; return self.send_json(submit_answer(sid,data.get("question_id",""),data.get("answer","")))
            if path=="/api/agent/diagnose":
                report=session_report(data.get("session_id","")); client=AgentArtsClient()
                return self.send_json(client.invoke(query="请生成简洁、可解释的学习诊断。",task="diagnosis",context={"weak_points":report["weak_points"],"accuracy":report["accuracy"]},session_id=data.get("session_id")))
            if path=="/api/agent/chat":
                client=AgentArtsClient(); query=str(data.get("query","")).strip()
                if not query: return self.send_json({"error":"query is required"},400)
                student_id=str(data.get("student_id","demo-student"))
                assignment=get_assignment(student_id)
                excerpts=search_materials(student_id,query,top_k=3)
                if active_qa_mode()=="vision":
                    slug=str(data.get("book_slug","")).strip() or None
                    raw_page=data.get("pdf_page")
                    try: page=int(raw_page) if raw_page not in (None,"") else None
                    except (TypeError,ValueError): raise ValueError("PDF 页码必须是整数")
                    sources=select_pages(query,slug,page)
                    for source in sources: render_page(source["slug"],source["page"])
                    urls=[signed_page_url(source["slug"],source["page"]) for source in sources] if client.is_live else ["https://example.invalid/mock-page.png"]
                    result=client.invoke_vision(query=query,image_urls=urls,page_sources=sources,student_materials=excerpts,session_id=data.get("session_id"))
                    result["textbook_pages"]=[{"title":s["title"],"slug":s["slug"],"pdf_page":s["page"]} for s in sources]
                else:
                    concepts=search_concepts(query)
                    result=client.invoke(query=query,task="knowledge_qa",context={"course":"初中数学七至九年级","selected_textbooks":[item["title"] for item in assignment["textbooks"]],"textbook_materials":concepts,"student_materials":excerpts},session_id=data.get("session_id"))
                    result["concept_sources"]=[item["section"] for item in concepts]
                    result["concept_references"]=[{"title":item["section"],"url":item["url"]} for item in concepts if item.get("url")]
                result["material_sources"]=[item["filename"] for item in excerpts]
                return self.send_json(result)
            if path=="/api/materials":
                result=add_material(str(data.get("student_id","demo-student")),str(data.get("filename","")),str(data.get("content_base64","")))
                return self.send_json(result,201)
            if path=="/api/textbook-assignment":
                result=assign_textbooks(str(data.get("student_id","demo-student")),str(data.get("region","")),int(data.get("grade",0)),str(data.get("edition","")),data.get("confirmed") is True)
                return self.send_json(result)
        except ValueError as exc: return self.send_json({"error":str(exc)},400)
        except (FileNotFoundError,RuntimeError) as exc: return self.send_json({"error":str(exc)},503)
        except AgentArtsError as exc: return self.send_json({"error":str(exc)},502)
        return self.send_json({"error":"not found"},404)
    def do_DELETE(self):
        parsed=urlparse(self.path); path=parsed.path
        if path.startswith("/api/materials/"):
            material_id=path.rsplit("/",1)[-1]
            student_id=parse_qs(parsed.query).get("student_id",["demo-student"])[0]
            if delete_material(student_id,material_id): return self.send_json({"deleted":True})
            return self.send_json({"error":"material not found"},404)
        return self.send_json({"error":"not found"},404)
    def serve_static(self,path):
        names={"/":"index.html","/index.html":"index.html","/app.js":"app.js","/render.js":"render.js","/styles.css":"styles.css"}
        name=names.get(path)
        if name:
            file=STATIC/name
        elif re.fullmatch(r"/vendor/(?:marked\.umd\.js|purify\.min\.js|katex\.min\.(?:js|css)|fonts/KaTeX_[A-Za-z0-9_-]+\.(?:woff2?|ttf))",path):
            file=STATIC/path.lstrip("/")
        else:
            return self.send_json({"error":"not found"},404)
        if not file.is_file(): return self.send_json({"error":"not found"},404)
        body=file.read_bytes(); mime=mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        self.send_response(200); self.send_header("Content-Type",mime+("; charset=utf-8" if mime.startswith("text/") or mime=="application/javascript" else "")); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--host",default="127.0.0.1"); parser.add_argument("--port",type=int,default=7901); args=parser.parse_args()
    init_db(); init_materials_db(); init_library_db(); server=ThreadingHTTPServer((args.host,args.port),Handler); print(f"Learning demo: http://{args.host}:{args.port}"); server.serve_forever()

if __name__=="__main__": main()
