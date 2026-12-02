import copy,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from support import examples,selection,verify_source,verify_inputs,read,VERSION
from feasibility_validate import validate,SCHEMA
from run import assess,feedback
from review import score
from jsonschema import Draft202012Validator

class FakeTokenizer:
    def encode(self,text,add_special_tokens=False):return list(text.encode('utf-8'))

class FeasibilityTests(unittest.TestCase):
    def test_schema_examples_and_source(self):
        Draft202012Validator.check_schema(SCHEMA)
        self.assertEqual(len(examples()),3)
        self.assertTrue(verify_source()['passed'])
        self.assertTrue(verify_inputs())
        q=selection()['questions']
        self.assertEqual((len(q),sum(x['stratum']=='challenge' for x in q)),(24,12))
        self.assertEqual({x['structure'] for x in q if x['stratum']=='challenge'},{'pooling','shared_source','repeated'})
    def test_forged_quote_and_unlinked_unit(self):
        _,question,answer=next(x for x in examples() if x[0].startswith('field'))
        forged=copy.deepcopy(answer);forged['relations'][0]['e']='not in question'
        self.assertIn('evidence_not_found',[x['code'] for x in validate(forged,question)['errors']])
        unlinked=copy.deepcopy(answer);unlinked['relations'][0]['unit']='unknown'
        self.assertIn('unlinked_name',[x['code'] for x in validate(unlinked,question)['errors']])
    def test_invalid_relation_shape_and_cycle(self):
        _,question,answer=next(x for x in examples() if x[0].startswith('field'))
        bad=copy.deepcopy(answer);bad['relations'][0]['factor']=''
        self.assertFalse(validate(bad,question)['valid'])
        cycle=copy.deepcopy(answer);cycle['relations'].append({'type':'inside','child':'trays','parent':'seedlings','e':'trays each hold six seedlings'})
        self.assertIn('inside_cycle',[x['code'] for x in validate(cycle,question)['errors']])
    def test_factor_omission_is_human_review(self):
        _,question,answer=next(x for x in examples() if x[0].startswith('field'))
        omitted=copy.deepcopy(answer);omitted['factors']=[];omitted['relations']=[x for x in omitted['relations'] if x['type']!='assigned_to']
        self.assertTrue(validate(omitted,question)['valid'])
    def test_forged_pooling_count(self):
        _,question,answer=next(x for x in examples() if x[0].startswith('assay'))
        forged=copy.deepcopy(answer);forged['relations'][-1]['count']=7
        self.assertIn('number_not_supported',[x['code'] for x in validate(forged,question)['errors']])
        self.assertFalse(__import__('feasibility_validate').supported_count(3,'3-4 plants pooled'))
    def test_assess_and_feedback(self):
        _,question,answer=next(x for x in examples() if x[0].startswith('field'))
        raw=json.dumps(answer)
        good=assess(raw,question,'stop',FakeTokenizer())
        self.assertTrue(good['hard_error_free'])
        bad=assess('{bad',question,'stop',FakeTokenizer())
        self.assertFalse(bad['hard_error_free'])
        errors,messages=feedback(question,'{bad',bad)
        self.assertEqual(errors[0]['code'],'raw_json')
        self.assertEqual(messages[-1]['role'],'user')
    def test_review_bars(self):
        q=selection()['questions']
        run={'complete':True,'job_id':'synthetic','final_hard_error_free':24,'rows':[{'id':x['id'],'stratum':x['stratum'],'final_hard_error_free':True} for x in q]}
        decisions={'version':VERSION,'job_id':'synthetic','reviewer':'Synthetic reviewer','reviewer_type':'human_delegate','owner_review':False,
                   'decisions':[{'id':x['id'],'all_relations_correct':True,'factors_complete':True,'invented_relation':False,'reason':'Synthetic test'} for x in q]}
        self.assertTrue(score(run,decisions)['feasibility_passed'])
        decisions['decisions'][0]['invented_relation']=True
        self.assertFalse(score(run,decisions)['feasibility_passed'])
        decisions['decisions'][0]['invented_relation']=False
        for x in decisions['decisions'][:4]:x['factors_complete']=False
        self.assertFalse(score(run,decisions)['feasibility_passed'])

if __name__=='__main__':unittest.main()
