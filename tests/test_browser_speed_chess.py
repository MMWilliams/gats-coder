import copy
import pytest
from experiments.browser_speed_chess import parse_choice, verify_clock, decision_matches

def clock():
    return {'initial':180,'remaining':{'w':178,'b':179.75},'error':None,'flag':None,'stopped':False,'started':2250,'ended':None,
        'events':[{'ply':1,'color':'w','seconds':2,'remaining':178,'at':2000},
                  {'ply':2,'color':'b','seconds':.25,'remaining':179.75,'at':2250}]}

def test_actual_elapsed_time_is_charged_to_each_side():
    c=clock(); original=copy.deepcopy(c)
    assert verify_clock(c,[{'color':'w'},{'color':'b'}])=={'w':178,'b':179.75}
    assert c==original

@pytest.mark.parametrize('change',[{'error':'missed'}, {'events':[]},
    {'remaining':{'w':181,'b':179}}, {'flag':'w','stopped':True}])
def test_missing_or_contradictory_clock_evidence_is_rejected(change):
    with pytest.raises(AssertionError):
        verify_clock(clock()|change,[{'color':'w'},{'color':'b'}])

def test_flag_fall_requires_zero_time_and_stopped_clock():
    c=clock()|{'flag':'w','stopped':True,'remaining':{'w':0,'b':179.75},'ended':180250}
    verify_clock(c,[{'color':'w'},{'color':'b'}])

def test_zero_clock_without_elapsed_flag_evidence_is_rejected():
    c=clock()|{'flag':'w','stopped':True,'remaining':{'w':0,'b':179.75},'ended':10001}
    with pytest.raises(AssertionError,match='elapsed'):
        verify_clock(c,[{'color':'w'},{'color':'b'}])

@pytest.mark.parametrize('timestamp',[1500,2200,100000])
def test_inconsistent_transition_timestamps_are_rejected(timestamp):
    c=clock();c['events'][1]['at']=timestamp
    with pytest.raises(AssertionError):
        verify_clock(c,[{'color':'w'},{'color':'b'}])

@pytest.mark.parametrize('value',['{"move":"e2e5"}','{"move":"e2e4","extra":1}','[]','bad'])
def test_model_cannot_supply_an_unlisted_or_malformed_move(value):
    with pytest.raises((ValueError,TypeError)):
        parse_choice(value,['e2e4'])

def test_legal_move_is_returned_unchanged():
    assert parse_choice('{"move":"e2e4"}',['e2e4'])=='e2e4'

def test_rejected_malformed_attempt_does_not_poison_a_later_valid_choice():
    records=[{'position_ply':0,'response':'bad','legal_moves':['e2e4']},
             {'position_ply':0,'response':'{"move":"e2e4"}','legal_moves':['e2e4']}]
    assert not decision_matches(records[0],0,'e2e4')
    assert any(decision_matches(d,0,'e2e4') for d in records)
    assert not decision_matches(records[1],2,'e2e4')
