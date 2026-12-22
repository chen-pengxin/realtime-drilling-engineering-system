"""Lossless neighbor transport using the collision service's six-column format."""
from app.shared.survey_wire import compact_surveys


def compact_obstacles(payload):
    result=dict(payload)
    result['obstacles']=compact_surveys(payload.get('obstacles',[]))
    return result
