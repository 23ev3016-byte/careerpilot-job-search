const assert=require('node:assert/strict');
const {canonical,readData}=require('./popup.js');
assert.equal(canonical('https://jobs.lever.co/acme/id/apply'),'https://jobs.lever.co/acme/id');
assert.throws(()=>canonical('https://jobs.lever.co.evil.test/acme/id'));
assert.throws(()=>canonical('https://www.linkedin.com/jobs/view/123'));
assert.throws(()=>canonical('http://jobs.lever.co/acme/id'));
assert.deepEqual(readData(JSON.stringify({target_url:'https://jobs.ashbyhq.com/acme/id',full_name:'Candidate',email:'x@example.com',password:'ignored',portfolio:'javascript:alert(1)'})).values,{full_name:'Candidate',email:'x@example.com'});
console.log('Browser assistant input checks passed');

assert.notEqual(canonical('https://job-boards.greenhouse.io/acme/jobs/12?gh_jid=12'),canonical('https://job-boards.greenhouse.io/acme/jobs/12?gh_jid=99'));
assert.throws(()=>canonical('https://jobs.lever.co/acme'));
const {inspectOrFill}=require('./popup.js');
class Input{
 constructor(name,type,value=''){this.name=name;this.id=name;this.type=type;this._value=value;this.disabled=false;this.readOnly=false;this.autocomplete=''}
 get value(){return this._value} set value(v){this._value=v}
 getClientRects(){return [1]} dispatchEvent(){}
}
global.HTMLInputElement=Input;
global.location={href:'https://jobs.lever.co/acme/123/apply'};
const first=new Input('first_name','text'),email=new Input('email','email','existing@example.com'),password=new Input('password','password'),last=new Input('last_name','text');
global.document={querySelectorAll:()=>[first,email,password,last]};
const data={first_name:'Given',last_name:'Family',email:'new@example.com'};
const path=canonical(location.href);
const preview=inspectOrFill(data,path,false);
assert.equal(first.value,'');
assert.equal(preview.fields[0].state,'ready');
inspectOrFill(data,path,true);
assert.equal(first.value,'Given');assert.equal(last.value,'Family');assert.equal(email.value,'existing@example.com');assert.equal(password.value,'');
assert.ok(inspectOrFill(data,'https://jobs.lever.co/acme/999',true).error);
console.log('Form simulation: preview, fill, overwrite protection, path binding passed');
