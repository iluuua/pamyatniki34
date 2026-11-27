"""Keep Markdown exposure limited to the published manifest and discovery docs."""
import json
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
pages=json.loads((root/'content/pages.json').read_text())
paths=['/']+[p['path'] for p in pages if p['published']]
assert len(paths)==len(set(paths))
assert all(re.fullmatch(r'/(?:|(?:uslugi|stati|katalog|raboty|informaciya)/(?:[a-z0-9-]+/)?)',p) for p in paths)
file=root/'deploy/nginx.conf';text=file.read_text()
def replace_map(name,rows):
    global text
    text,count=re.subn(r'map [^\n]+ '+re.escape(name)+r' \{\n.*?\n\}', lambda _: '\n'.join(rows), text, count=1, flags=re.S)
    assert count==1,name
# Anchored regex keys preserve case-sensitive paths without increasing the
# server-wide map hash bucket size for long published URLs.
replace_map('$p34_markdown_uri',['map $uri $p34_markdown_uri {','    default "";']+[f'    ~^{re.escape(p)}$ {p}index.md;' for p in paths]+['}'])
replace_map('$p34_markdown_canonical',['map $uri $p34_markdown_canonical {','    default "";']+[f'    ~^{re.escape(p+"index.md")}$ https://pamyatniki34.ru{p};' for p in paths]+['}'])
# $uri excludes the query string, so anchored paths cover query requests.
replace_map('$p34_markdown_robots',['map $uri $p34_markdown_robots {','    default "noindex, follow";']+[f'    ~^{re.escape(p)}$ "";' for p in paths]+['}'])
pattern='|'.join(re.escape(p+'index.md') for p in paths)
text,count=re.subn(r'    location ~ \^\(\?:/index\\\.md\|[^\n]+\)\$ \{',lambda _:f'    location ~ ^(?:{pattern})$ {{',text,count=1)
assert count==1,'Markdown location'
marker='    location ^~ /api/ {'
start=text.index(marker)
routes='''    # Agent API reads the published snapshot only; its storage is separate.
    location = /api/catalog {
        proxy_pass http://127.0.0.1:8795;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 10s;
        add_header Cache-Control "no-store" always;
        add_header X-Robots-Tag "noindex, nofollow" always;
    }
    location = /api/catalog/pages {
        proxy_pass http://127.0.0.1:8795;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 10s;
        add_header Cache-Control "no-store" always;
        add_header X-Robots-Tag "noindex, nofollow" always;
    }
    location ~ ^/(?:oauth/(?:authorize|token|revoke|jwks)|agent/(?:register|healthz))$ {
        limit_req zone=p34_site_20261006 burst=60 nodelay;
        limit_req zone=p34_api_20261006 burst=10 nodelay;
        client_max_body_size 4k;
        proxy_pass http://127.0.0.1:8795;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 10s;
        add_header Cache-Control "no-store" always;
        add_header X-Robots-Tag "noindex, nofollow" always;
    }
    location = /.well-known/api-catalog {
        types { }
        default_type application/linkset+json;
        add_header X-Content-Type-Options nosniff always;
        limit_except GET { deny all; }
        try_files $uri =404;
    }
    location ~ ^/\\.well-known/oauth-(?:protected-resource|authorization-server)$ {
        types { }
        default_type application/json;
        add_header X-Content-Type-Options nosniff always;
        limit_except GET { deny all; }
        try_files $uri =404;
    }
    location ~ ^/agent/(?:openapi|reviews-openapi)\\.json$ {
        types { }
        default_type application/json;
        limit_except GET { deny all; }
        try_files $uri =404;
    }
    location ~ ^/(?:auth\\.md|agent/api-docs\\.md)$ {
        types { }
        default_type text/markdown;
        charset utf-8;
        charset_types text/markdown;
        add_header X-Robots-Tag "noindex, follow" always;
        limit_except GET { deny all; }
        try_files $uri =404;
    }
    location ^~ /_data/ { return 404; }
'''
if 'location = /api/catalog {' not in text: text=text[:start]+routes+text[start:]
file.write_text(text)
print('Public routes:',len(paths),'Markdown versions and explicit discovery/API endpoints')
