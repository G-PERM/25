import json,os,sys,time,webbrowser,http.server,urllib.parse,requests
C=json.load(open("client_secret.json"))["installed"]
API="https://www.googleapis.com/youtube/v3/playlistItems"
def login():
    box={}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(s):
            box.update(urllib.parse.parse_qsl(urllib.parse.urlparse(s.path).query))
            s.send_response(200);s.end_headers();s.wfile.write(b"done, close this tab")
        def log_message(*a):pass
    srv=http.server.HTTPServer(("127.0.0.1",0),H)
    uri=f"http://127.0.0.1:{srv.server_port}"
    webbrowser.open(C["auth_uri"]+"?"+urllib.parse.urlencode({"client_id":C["client_id"],"redirect_uri":uri,"response_type":"code","scope":"https://www.googleapis.com/auth/youtube","access_type":"offline","prompt":"consent"}))
    srv.handle_request()
    r=requests.post(C["token_uri"],data={"code":box["code"],"client_id":C["client_id"],"client_secret":C["client_secret"],"redirect_uri":uri,"grant_type":"authorization_code"})
    r.raise_for_status()
    return r.json()
def token():
    t=json.load(open("token.json")) if os.path.exists("token.json") else {}
    if t.get("expires",0)<time.time()+60:
        r=requests.post(C["token_uri"],data={"client_id":C["client_id"],"client_secret":C["client_secret"],"refresh_token":t["refresh_token"],"grant_type":"refresh_token"}) if "refresh_token" in t else None
        n=r.json() if r is not None and r.ok else login()
        t={**t,**n,"expires":time.time()+n["expires_in"]}
        json.dump(t,open("token.json","w"))
    return t["access_token"]
def call(method,**kw):
    r=requests.request(method,API,headers={"Authorization":"Bearer "+token()},timeout=60,**kw)
    if not r.ok:raise RuntimeError(f"{r.status_code} {r.text}")
    return r.json()
def main(path,pl):
    eps=json.load(open(path,encoding="utf-8"))
    seen=set();p=None
    while True:
        d=call("GET",params={"part":"contentDetails","playlistId":pl,"maxResults":50,"pageToken":p})
        seen.update(i["contentDetails"]["videoId"] for i in d["items"])
        p=d.get("nextPageToken")
        if not p:break
    for n,e in eps.items():
        v=e["video_id"]
        if v in seen:continue
        try:call("POST",params={"part":"snippet"},json={"snippet":{"playlistId":pl,"resourceId":{"kind":"youtube#video","videoId":v}}})
        except Exception as x:sys.exit(f"ABORTED at episode {n} ({v}): {x}")
        seen.add(v);print(n,v)
try:main(*sys.argv[1:3])
except Exception as x:sys.exit(f"ABORTED: {x}")