"""Small first-stage format; model supplies names and quotes, never IDs."""
from pathlib import Path
import json
HERE = Path(__file__).resolve().parent
Q = {'type':'string','minLength':1}
E = {'oneOf':[Q,{'type':'object','properties':{'q':Q,'n':{'type':'integer','minimum':1}},'required':['q','n'],'additionalProperties':False}]}
FACT = {'type':'object','properties':{'name':Q,'e':E},'required':['name','e'],'additionalProperties':False}
TARGET = {'type':'object','properties':{'name':Q,'e':E},'required':['name'],'additionalProperties':False}
def obj(extra,required):return {'type':'object','properties':{'name':Q,'e':E,**extra},'required':['name','e',*required],'additionalProperties':False}
FACTOR=obj({'role':{'enum':['applied','measured','blocking','grouping']},'role_e':E,'levels':{'type':'array','items':FACT},'levels_complete':{'type':'boolean'},'levels_complete_e':E,'assigned_to':TARGET,'observed_on':TARGET},['role'])
FACTOR['dependentRequired']={'levels_complete_e':['levels_complete']}
UNIT=obj({'role':{'enum':['experimental','observation','sampling','housing','lineage']},'role_e':E,'inside':TARGET},['role'])
COUNT={'type':'object','properties':{'amount':{'type':'integer','minimum':0},'e':E,'what':Q,'what_e':E,'per':Q,'per_e':E},'required':['amount','e','what'],'additionalProperties':False}
MISSING={'type':'object','properties':{'question':Q,'e':E},'required':['question'],'additionalProperties':False}
SCHEMA={'$schema':'https://json-schema.org/draft/2020-12/schema','$id':'urn:biodes:stage1:0.1','type':'object','properties':{'v':{'const':'stage1.0.1'},'request':FACT,'organisms':{'type':'array','items':FACT},'factors':{'type':'array','items':FACTOR},'units':{'type':'array','items':UNIT},'responses':{'type':'array','items':FACT},'counts':{'type':'array','items':COUNT},'missing':{'type':'array','items':MISSING},'ambiguity':MISSING},'required':['v'],'additionalProperties':False}

def save_schema():
    (HERE/'schema.stage1.0.1.json').write_text(json.dumps(SCHEMA,indent=2)+'\n')
