import {mkdir,readFile,writeFile} from 'node:fs/promises';

const origin='https://pamyatniki34.ru';
const resource=origin+'/api/catalog';
const pages=JSON.parse(await readFile('content/pages.json','utf8')).filter(p=>p.published);
await mkdir('dist/.well-known',{recursive:true});
await mkdir('dist/agent',{recursive:true});
await mkdir('dist/_data',{recursive:true});
const json=async(path,value)=>writeFile('dist/'+path,JSON.stringify(value,null,2)+'\n');
const entries=[];
for(const page of [{path:'/',title:'Мастерская памятников в Волгограде',description:'Памятники, установка, оформление и уход за участком.',kind:'home'},...pages]){
  entries.push({path:page.path,title:page.h1||page.title,description:page.intro||page.description,kind:page.kind,url:origin+page.path,
    markdown_url:origin+page.path+'index.md',markdown:await readFile('dist'+page.path+'index.md','utf8'),
    ...(page.kind==='faq'?{questions:page.questions}:{}),
    ...(page.image?{image_url:origin+'/images/'+page.image,image_caption:page.imageCaption||'Работа мастерской'}:{})});
}
await json('_data/catalog.json',{updated:new Date().toISOString().slice(0,10),source:origin+'/',pricing:'individual_quote',pages:entries});
await json('.well-known/api-catalog',{linkset:[
  {anchor:resource,'service-desc':[{href:origin+'/agent/openapi.json',type:'application/vnd.oai.openapi+json'}],
   'service-doc':[{href:origin+'/agent/api-docs.md',type:'text/markdown'}],status:[{href:origin+'/agent/healthz',type:'application/json'}]},
  {anchor:origin+'/api/reviews','service-desc':[{href:origin+'/agent/reviews-openapi.json',type:'application/vnd.oai.openapi+json'}],
   'service-doc':[{href:origin+'/agent/api-docs.md',type:'text/markdown'}]}
]});
await json('.well-known/oauth-protected-resource',{resource:origin,authorization_servers:[origin],scopes_supported:['content:read'],bearer_methods_supported:['header'],resource_documentation:origin+'/agent/api-docs.md'});
await json('.well-known/oauth-authorization-server',{
 issuer:origin,authorization_endpoint:origin+'/oauth/authorize',token_endpoint:origin+'/oauth/token',jwks_uri:origin+'/oauth/jwks',
 registration_endpoint:origin+'/agent/register',revocation_endpoint:origin+'/oauth/revoke',
 scopes_supported:['content:read'],grant_types_supported:['client_credentials','authorization_code'],response_types_supported:['code'],
 token_endpoint_auth_methods_supported:['client_secret_basic'],revocation_endpoint_auth_methods_supported:['client_secret_basic'],
 code_challenge_methods_supported:['S256'],service_documentation:origin+'/auth.md',
 agent_auth:{skill:origin+'/auth.md',register_uri:origin+'/agent/register',claim_uri:origin+'/agent/register',identity_types_supported:['anonymous'],
 anonymous:{credential_types_supported:['oauth_client_credentials']}}
});
const response={description:'Published website content',content:{'application/json':{schema:{type:'object'}}}};
await json('agent/openapi.json',{
 openapi:'3.1.0',info:{title:'Pamyatniki34 published content API',version:'1.0.0',description:'Read-only access to published pages. Prices require an individual quotation.'},servers:[{url:origin}],
 security:[{catalogOAuth:['content:read']}],
 paths:{'/api/catalog':{get:{operationId:'listPublishedPages',summary:'List or search published pages',parameters:[{name:'q',in:'query',schema:{type:'string',maxLength:100}}],responses:{'200':response,'401':{description:'Missing, expired or revoked access token'}}}},
 '/api/catalog/pages':{get:{operationId:'getPublishedPage',summary:'Get a page and its Markdown by canonical path',parameters:[{name:'path',in:'query',required:true,schema:{type:'string',example:'/katalog/'}}],responses:{'200':response,'401':{description:'Invalid access token'},'404':{description:'No published page with this path'}}}}},
 components:{securitySchemes:{catalogOAuth:{type:'oauth2',flows:{clientCredentials:{tokenUrl:origin+'/oauth/token',scopes:{'content:read':'Read published catalogue and website pages'}}}}}}
});
await json('agent/reviews-openapi.json',{openapi:'3.1.0',info:{title:'Pamyatniki34 published reviews',version:'1.0.0'},servers:[{url:origin}],paths:{'/api/reviews':{get:{operationId:'getPublishedReviews',summary:'Read reviews approved for publication',responses:{'200':{description:'Published reviews',content:{'application/json':{schema:{type:'object'}}}}}}}}});
await writeFile('dist/auth.md',`# auth.md

## Audience and access

Agents can read the published catalogue, website pages and FAQ. Registration creates an anonymous client with only the \`content:read\` scope. It does not create a customer account or grant access to inquiries, contact details submitted through forms, moderation or administration.

Public HTML, Markdown and llms.txt can be read without credentials. OAuth is used for the JSON catalogue API.

## Discovery

- Resource metadata: ${origin}/.well-known/oauth-protected-resource
- Authorization server: ${origin}/.well-known/oauth-authorization-server
- API catalogue: ${origin}/.well-known/api-catalog
- Documentation: ${origin}/agent/api-docs.md

The protected resource identifier and token audience are \`${origin}\`. The \`content:read\` scope applies to the published JSON content API.

## Anonymous registration

Send \`POST ${origin}/agent/register\` with \`Content-Type: application/json\` and the body \`{"identity_type":"anonymous","scope":"content:read"}\`.

The registration and claim endpoint is the same endpoint. A successful response is HTTP 201 and contains \`client_id\`, \`client_secret\`, \`client_secret_expires_at\`, the scope and supported grants. Credentials expire after 24 hours. Keep the secret private. Registration does not require an email or send messages.

## Get and use a token

Send \`POST ${origin}/oauth/token\` using HTTP Basic authentication with the returned client ID and secret. Use a form body \`grant_type=client_credentials&scope=content%3Aread\` and \`Content-Type: application/x-www-form-urlencoded\`.

The access token lasts 900 seconds. Send it as \`Authorization: Bearer ACCESS_TOKEN\` to \`GET ${resource}\` or \`GET ${resource}/pages?path=%2Fkatalog%2F\`. Query parameter \`q\` searches page titles and descriptions. Tokens are RS256 signed; public verification keys are at ${origin}/oauth/jwks.

## Authorization code

If a client needs the authorization-code flow, register up to three exact HTTPS \`redirect_uris\`. Request a code at ${origin}/oauth/authorize with \`response_type=code\`, the client ID, exact redirect URI, \`scope=content:read\`, \`state\`, \`code_challenge\` and \`code_challenge_method=S256\`.

This flow represents the same anonymous client and grants access only to content already published on the website. It does not authenticate a person. Codes expire after 300 seconds and are consumed once. Exchange a code at the token endpoint using HTTP Basic client authentication, the exact redirect URI and the PKCE \`code_verifier\`. A failed code exchange requires a new authorization request. Refresh tokens are not issued.

## Revoke and limits

Revoke an access token with \`POST ${origin}/oauth/revoke\`, HTTP Basic client authentication and a form body containing \`token\` and \`token_type_hint=access_token\`.

Registration and token endpoints are rate limited. HTTP 429 means retry later. Only anonymous registration is supported; verified-email and identity-assertion flows are not offered.

Passive discovery should read the documents above. Do not register clients or request tokens during a passive scan.
`);
await writeFile('dist/agent/api-docs.md',`# Pamyatniki34 content API

The API returns published pages, the catalogue and FAQ. Canonical URLs and Markdown accompany each entry. It provides no prices, quote calculation, inquiry records or administrative operations.

## Content

- \`GET /api/catalog\`: all published entries.
- \`GET /api/catalog?q=гранит\`: search titles and descriptions.
- \`GET /api/catalog/pages?path=/katalog/\`: a single published page.

Content endpoints require a Bearer token with \`content:read\`. Register and request a token as described in [auth.md](${origin}/auth.md). Expired or revoked tokens return HTTP 401 with a resource-metadata link.

## Published reviews

\`GET /api/reviews\` returns only reviews approved for publication and needs no OAuth token. The review submission form and inquiry form are not agent write interfaces. Their private records are not available in this API.

## Sources

Use the canonical URL when referencing a page. Mockups are labelled separately from completed work. Do not infer availability, prices, guarantees or dimensions from an image. Ask the workshop for an individual quotation.

Machine descriptions: [content OpenAPI](${origin}/agent/openapi.json), [published reviews OpenAPI](${origin}/agent/reviews-openapi.json). Status: [health endpoint](${origin}/agent/healthz).
`);
console.log('Discovery: RFC 9727 catalogue, OAuth metadata, auth.md; public content snapshot');
