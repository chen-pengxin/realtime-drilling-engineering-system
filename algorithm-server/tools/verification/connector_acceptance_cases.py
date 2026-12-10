"""Synthetic stations for repeatable connector acceptance; no field data."""
NORMAL_ROWS = [
    {'md':100.0,'inclination':1.0,'azimuth':10.0,'timestamp':'2026-12-10T00:00:00Z'},
    {'md':110.0,'inclination':2.0,'azimuth':12.0,'timestamp':'2026-12-10T00:00:01Z'},
    {'md':120.0,'inclination':3.0,'azimuth':15.0,'timestamp':'2026-12-10T00:00:02Z'},
]
QUALITY_ROWS = [
    {'md':100,'inclination':1,'azimuth':10},
    {'md':110,'inclination':2,'azimuth':12},
    {'md':110,'inclination':2,'azimuth':12},  # duplicate
    {'md':105,'inclination':1.5,'azimuth':11},  # before emitted MD
    {'md':120,'inclination':3},  # missing azimuth
    {'md':130,'inclination':181,'azimuth':15},  # invalid angle
    {'md':140,'inclination':4,'azimuth':18},  # must still be accepted
]


def horizontal_payload(count=7):
    return {'report_scope':'ANTI_COLLISION_NETWORK_REPORT',
            'wellbore':{'well_name':'独立验收井','wellbore_name':'验收井眼01'},
            'neighbors':[{'well_id':i,'well_name':f'模拟区块D-邻井组{i:02d}',
                          'wellbore_id':i,'wellbore_name':f'独立验收-长名称井眼{i:02d}',
                          'survey_version_id':100+i} for i in range(1,count+1)],
            'results':[{'neighbor_well_id':i,'neighbor_survey_version_id':100+i,'profile':[
                {'md':md,'neighbor_md':md+1,'center_distance':20,'sf':2+i/100,
                 'risk_level':'BLUE','reference_point':[md,0,md],
                 'neighbor_point':[md,20,md]} for md in (0,100,200)]} for i in range(1,count+1)],
            'trajectory':[{'md':md,'north':md,'east':0,'tvd':md} for md in (0,100,200)]}
