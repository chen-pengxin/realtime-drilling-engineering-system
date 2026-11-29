from app.shared.trajectory.revisions import preview_revision

def test_publication_skips_only_display_table_and_preserves_every_station(monkeypatch):
    payload={'revision_type':'FULL','rows':[{'md':0,'inclination':10,'azimuth':20},{'md':30,'inclination':12,'azimuth':22}],'reference':{'origin_north':1000000,'origin_east':999997,'origin_tvd':0}}
    full=preview_revision(payload)
    def forbidden(*a,**kw):raise AssertionError('Publication must not integrate a display-only table')
    monkeypatch.setattr('app.shared.trajectory.revisions.standard_table',forbidden)
    compact=preview_revision({**payload,'include_table':False})
    assert full['table'] and compact['table']==[]
    assert {k:v for k,v in full.items() if k!='table'}=={k:v for k,v in compact.items() if k!='table'}
