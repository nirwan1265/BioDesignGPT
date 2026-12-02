"""Synthetic range, feedback, relationship and 12-case gate checks."""
import hashlib,json,re,sys,unittest
from pathlib import Path
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from contract import SCHEMA
from stage1_validate import validate
from measure_tokens import fixtures,selection,verify_source,verify_inputs,read
from dry_run import VERSION,decoder_schema,ordered,evaluate,feedback_errors,feedback_messages,needs_feedback,summarize
from feedback_guidance import GUIDANCE,explain_errors
from review import summarize as review_summary

class Tokenizer:
    def encode(self,text,**kwargs):return [0]*100

class Stage105Tests(unittest.TestCase):
    def test_schema_examples_and_frozen_inputs(self):
        self.assertEqual(SCHEMA,read(HERE/'schema.stage1.0.5.json'))
        self.assertEqual(len(fixtures()),7)
        for name,c,s in fixtures():
            with self.subTest(name=name):
                self.assertEqual(c['v'],'stage1.0.5')
                self.assertEqual(validate(c,s),read(HERE/'examples'/f'{name}.expanded.json'))
                self.assertTrue(Draft202012Validator(decoder_schema()).is_valid(ordered(c,decoder_schema())))
        self.assertEqual(verify_inputs(),read(HERE/'INPUTS.stage1.0.5.json')['sha256'])

    def test_count_range_requires_both_bounds_and_one_quote(self):
        source={'text':'Use 3–5 wells per tray.'}
        base={'v':'stage1.0.5','counts':[{'amount_min':3,'amount_max':5,'e':'3–5 wells','what':'wells','per':'tray'}]}
        result=validate(base,source)
        self.assertTrue(result['valid'])
        self.assertEqual((result['expanded']['counts'][0]['amount_min'],result['expanded']['counts'][0]['amount_max']),(3,5))
        self.assertTrue(Draft202012Validator(SCHEMA).is_valid(base))
        for change in ({'amount_max':None},{'amount':3},{'amount_min':0},{'amount_max':'5'}):
            with self.subTest(change=change):
                d=json.loads(json.dumps(base));q=d['counts'][0]
                for k,v in change.items():
                    if v is None:q.pop(k)
                    else:q[k]=v
                self.assertFalse(Draft202012Validator(SCHEMA).is_valid(d))
        d=json.loads(json.dumps(base));d['counts'][0]['amount_max']=4
        self.assertIn('range_not_supported',[e['code'] for e in validate(d,source)['errors']])
        d['counts'][0]['amount_min']=5;d['counts'][0]['amount_max']=3
        self.assertIn('range_order',[e['code'] for e in validate(d,source)['errors']])

    def test_number_of_levels_range_and_named_limit(self):
        source={'text':'Choose 2 to 4 media types: alpha, beta, gamma, delta, epsilon.'}
        base={'v':'stage1.0.5','factors':[{'name':'media types','e':'media types','role':'grouping',
            'n_levels':{'amount_min':2,'amount_max':4,'e':'2 to 4 media types'}}]}
        self.assertTrue(validate(base,source)['valid'])
        base['factors'][0]['levels']=[{'name':x,'e':x} for x in ('alpha','beta','gamma','delta','epsilon')]
        self.assertIn('level_count_below_named_levels',[e['code'] for e in validate(base,source)['errors']])

    def test_range_grammar_is_arithmetic_and_complete(self):
        cases=[('Use 1,000-2,000 wells.',1000,2000,True),
               ('Use between 2 and 4 wells.',2,4,True),
               ('Use 3 to 5 wells.',3,5,True),
               ('Use 3—5 wells.',3,5,True),
               ('Use 13-5 wells.',3,5,False),
               ('Use F3-5 wells.',3,5,False),
               ('Use 3-5.5 wells.',3,5,False),
               ('Use 3-5% wells.',3,5,False),
               ('Use 3-5 % wells.',3,5,False),
               ('Use 3-5 percent wells.',3,5,False),
               ('Use 3 and 5 wells.',3,5,False)]
        for text,low,high,want in cases:
            with self.subTest(text=text):
                quote=text.removeprefix('Use ').removesuffix(' wells.')
                d={'v':'stage1.0.5','counts':[{'amount_min':low,'amount_max':high,'e':quote,'what':'wells'}]}
                # Put the same quoted noun in the source while preserving the numeral context.
                d['counts'][0]['e']=text.removeprefix('Use ').removesuffix('.')
                got=validate(d,{'text':text})['valid']
                self.assertEqual(got,want)

    def test_feedback_guidance_is_fixed_and_preserves_errors(self):
        source={'text':'Use three trays.'}
        bad={'v':'stage1.0.5','counts':[{'amount':7,'e':'three trays','what':'trays'}]}
        raw=json.dumps(ordered(bad,decoder_schema()),separators=(',',':'))
        result=evaluate(raw,source,'stop',Tokenizer())
        self.assertTrue(needs_feedback(result))
        errors=feedback_errors(result)
        self.assertEqual(errors[0]['code'],'number_not_supported')
        self.assertEqual(errors[0]['quote'],'three trays')
        enriched=explain_errors(errors)
        self.assertEqual(enriched[0]['value'],7)
        self.assertIn('range',enriched[0]['guidance'])
        messages=feedback_messages(source['text'],raw,errors)
        self.assertEqual(messages[-2]['content'],raw)
        self.assertIn('three trays',messages[-1]['content'])
        self.assertIn('repair guidance',messages[-1]['content'])
        codes=set(re.findall(r"err\('([^']+)'",(HERE/'stage1_validate.py').read_text()))
        self.assertTrue(codes|{'raw_json','incomplete_generation'}<=set(GUIDANCE))

    def test_structural_invariant_and_cycles_preserved(self):
        d={'v':'stage1.0.5','units':[{'name':'wells','e':'wells','role':'experimental','inside':{'name':'plates'}},
            {'name':'plates','e':'plates','role':'observation'}]}
        source={'text':'wells inside plates'}
        self.assertIn('experimental_inside_observation',[e['code'] for e in validate(d,source)['errors']])
        d['units'][0]['role']='observation';d['units'][1]['role']='experimental'
        self.assertTrue(validate(d,source)['valid'])
        d['units'][1]['inside']={'name':'wells'}
        self.assertIn('unit_cycle',[e['code'] for e in validate(d,source)['errors']])

    def test_fresh_selection_is_new_and_hash_fixed(self):
        fresh=selection('fresh');ids=[q['id'] for q in fresh['questions']]
        self.assertEqual(len(ids),12)
        self.assertTrue(verify_source(ROOT,'fresh')['verified'])
        old=set()
        for pattern in ('dev_questions*.json','protocol_questions*.json'):
            for p in (ROOT/'reading').rglob(pattern):
                if p.parent==HERE:continue
                old.update(q['id'] for q in json.loads(p.read_text()).get('questions',[]))
        self.assertFalse(old&set(ids))
        rows=[json.loads(x) for x in (ROOT/fresh['source_path']).read_text().splitlines()]
        rank=sorted((hashlib.sha256((fresh['selection_salt']+r['id']).encode()).hexdigest(),r) for r in rows if r['id'] not in old)
        chosen=[];papers=set()
        for _,r in rank:
            if r['paper'] in papers:continue
            chosen.append(r['id']);papers.add(r['paper'])
            if len(chosen)==12:break
        self.assertEqual(chosen,ids)

    def test_twelve_case_bars_and_reviewer_provenance(self):
        ids=[q['id'] for q in selection('fresh')['questions']]
        rows=[{'id':identifier,'hard_error_free':i<10,'fully_resolved':i==0,
            'pending_items_by_type':{},'validation':{'review':[]},'minified_tokens':300} for i,identifier in enumerate(ids)]
        final=summarize(rows)
        self.assertTrue(final['size_gate_passed'])
        run={'version':VERSION,'set':'fresh','job_id':'fake','answers':rows,
             'first_pass_summary':{'hard_error_free_count':5},'after_feedback_summary':final}
        decisions={'version':VERSION,'set':'fresh','job_id':'fake','reviewer':'Named AI reviewer',
            'reviewer_type':'delegated_ai','delegated_by':'Nirwan Tandukar',
            'answers':[{'id':identifier,'decision':'accepted' if i<8 else 'rejected','reason':'reviewed'} for i,identifier in enumerate(ids)]}
        report=review_summary(run,decisions)
        self.assertTrue(report['fresh_both_bars_met'])
        self.assertEqual(report['denominator'],12)
        self.assertFalse(report['owner_review'])
        self.assertFalse(report['pilot_authorized'])
        rows[9]['hard_error_free']=False;run['after_feedback_summary']=summarize(rows)
        self.assertFalse(review_summary(run,decisions)['fresh_both_bars_met'])
        rows[9]['hard_error_free']=True;run['after_feedback_summary']=summarize(rows)
        decisions['answers'][7]['decision']='rejected'
        self.assertFalse(review_summary(run,decisions)['fresh_both_bars_met'])

if __name__=='__main__':unittest.main()
