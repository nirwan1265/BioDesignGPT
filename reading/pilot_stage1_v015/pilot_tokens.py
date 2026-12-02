#!/usr/bin/env python3
"""Verify frozen stage-one inputs and measure all 60 teacher chats with r3."""
import argparse,math
from pathlib import Path
from pilot_support import (HERE,VERSION,SET,artifact,selection,verify_source,verify_inputs,
                           frozen_tokens,sha,dump,write)

def measure(tokenizer_dir):
    from transformers import AutoTokenizer
    pinned=frozen_tokens.read(frozen_tokens.TOKENIZER_MANIFEST)
    directory=Path(tokenizer_dir)
    names=('tokenizer.json','tokenizer_config.json','chat_template.jinja')
    for name in names:
        if sha(directory/name)!=pinned['files']['hf/'+name]['sha256']:
            raise ValueError('r3 tokenizer hash mismatch: '+name)
    tok=AutoTokenizer.from_pretrained(str(directory),local_files_only=True,trust_remote_code=False)
    count=lambda value:len(tok.encode(value,add_special_tokens=False))
    prompt=(HERE.parent/'stage1_v015/PROMPT.stage1.0.5.txt').read_text()
    fixtures=[]
    for name,compact,source in frozen_tokens.fixtures():
        answer=dump(compact)
        chat=tok.apply_chat_template(frozen_tokens.messages(source['text'],shots=False)+[{'role':'assistant','content':answer}],tokenize=False,add_generation_prompt=False)
        fixtures.append({'name':name,'compact_tokens':count(answer),'training_tokens':count(chat)})
    questions=[]
    for q in selection()['questions']:
        chat=tok.apply_chat_template(frozen_tokens.messages(q['prompt']),tokenize=False,add_generation_prompt=True)
        questions.append({'id':q['id'],'split':q['split'],'question_tokens':count(q['prompt']),
                          'teacher_input_tokens':count(chat)})
    sizes=sorted(r['compact_tokens'] for r in fixtures)
    passed=(count(prompt)<=512 and max(sizes)<=700 and max(r['training_tokens'] for r in fixtures)<=2048
            and all(r['teacher_input_tokens']+1536<=8192 for r in questions))
    return {'version':VERSION,'set':SET,'prompt_tokens':count(prompt),'fixtures':fixtures,'questions':questions,
            'fixture_output_max':max(sizes),'fixture_output_p95':sizes[math.ceil(.95*len(sizes))-1],
            'passed':passed,'tokenizer_files_sha256':{name:sha(directory/name) for name in names}}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--tokenizer-dir',required=True);p.add_argument('--out-root',required=True,type=Path)
    p.add_argument('--job-id',required=True);a=p.parse_args()
    if not a.job_id.replace('_','').replace('-','').isalnum():p.error('invalid job ID')
    hashes=verify_inputs();sources=verify_source()
    result=measure(a.tokenizer_dir)
    result.update(job_id=a.job_id,tokenizer_path=str(Path(a.tokenizer_dir).resolve()),
                  input_hashes=hashes,source_verification=sources)
    directory=a.out_root/f'reading_pilot_{VERSION}_{a.job_id}'
    directory.mkdir(parents=True,exist_ok=False)
    path=artifact(directory,'tokens',a.job_id)
    write(path,result)
    print(dump({'passed':result['passed'],'report':str(path)}))
    return 0 if result['passed'] else 2
if __name__=='__main__':raise SystemExit(main())
