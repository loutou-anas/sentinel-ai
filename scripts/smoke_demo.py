"""Check the actual local production-build proxy, API and auth boundary."""
import argparse
from html.parser import HTMLParser
import json
from urllib.error import HTTPError
from urllib.request import urlopen
from urllib.parse import urljoin

class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="script" and attrs.get("src","").startswith("/assets/"):
            self.scripts.append(attrs["src"])

def get(base,path):
    with urlopen(urljoin(base,path),timeout=12) as response:
        return response.status,dict(response.headers.items()),response.read()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base",default="http://127.0.0.1:5173/")
    args=parser.parse_args()
    status,headers,body=get(args.base,"/")
    assert status==200
    assert "Content-Security-Policy" in headers,"Static proxy security header missing"
    assets=Assets()
    assets.feed(body.decode("utf-8"))
    assert assets.scripts,"Expected production-built JavaScript assets"
    for path in assets.scripts:
        status,_,payload=get(args.base,path)
        assert status==200 and payload
    status,_,body=get(args.base,"/api/health/")
    data=json.loads(body)
    assert status==200 and data["status"]=="healthy" and all(data["checks"].values()),data
    for path in ("/api/alerts/","/api/auth/me/","/api/events/","/api/data/replays/"):
        try:
            get(args.base,path)
        except HTTPError as exc:
            assert exc.code==401,f"Unexpected status for {path}: {exc.code}"
        else:
            raise AssertionError(f"Unauthenticated protected route returned success: {path}")
    print("Static build, assets, API proxy, MySQL, Redis and unauthenticated route checks passed.")

if __name__=="__main__":
    main()
