"""One tested API contract, independently deployable LAN process roles."""
import os

ROLES={'all','parsing','connector','prediction','training','planning','collision'}

def role():
    value=os.getenv('DRILLING_SERVICE_ROLE','all').strip().lower()
    if value not in ROLES:raise ValueError('DRILLING_SERVICE_ROLE is invalid')
    return value

def owns(path,selected):
    if selected=='all' or path in {'/health','/internal/runtime-config'}:return True
    if path.startswith(('/docs','/openapi.json','/redoc')):return True
    path=path.removeprefix('/api/algorithm')
    if path.startswith(('/internal/connectors','/realtime/')):return selected=='connector'
    if path=='/internal/experiments/reset-runtime':return selected in {'collision','prediction'}
    if path.startswith(('/internal/sources','/source/','/survey/')):return selected=='parsing'
    if path.startswith(('/trajectory-plan/','/internal/trajectory-plan/')):return selected=='planning'
    if path.startswith(('/anti-collision/','/engine/')):return selected=='collision'
    if path=='/infer' or path.startswith('/prediction/'):return selected=='prediction'
    if path.startswith(('/train/','/models','/files')) or path=='/resources':return selected=='training'
    return selected=='collision' and path.startswith('/report/')

def restrict(app):
    selected=role()
    app.router.routes[:]=[r for r in app.router.routes if owns(r.path,selected)]
    app.openapi_schema=None
