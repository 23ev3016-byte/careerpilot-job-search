const assert=require('node:assert/strict');
const {canonical,readData}=require('./popup.js');
assert.equal(canonical('https://jobs.lever.co/acme/id/apply'),'https://jobs.lever.co/acme/id');
assert.throws(()=>canonical('https://jobs.lever.co.evil.test/acme/id'));
assert.throws(()=>canonical('https://www.linkedin.com/jobs/view/123'));
assert.throws(()=>canonical('http://jobs.lever.co/acme/id'));
assert.deepEqual(readData(JSON.stringify({target_url:'https://jobs.ashbyhq.com/acme/id',full_name:'Candidate',email:'x@example.com',password:'ignored',portfolio:'javascript:alert(1)'})).values,{full_name:'Candidate',email:'x@example.com'});
console.log('Browser assistant input checks passed');
