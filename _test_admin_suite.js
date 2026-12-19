const http = require('http');

function request(method, path, data = null) {
  return new Promise((resolve, reject) => {
    const postData = data ? JSON.stringify(data) : null;
    const options = {
      hostname: '127.0.0.1',
      port: 5500,
      path: path,
      method: method,
      headers: {
        'Content-Type': 'application/json',
        ...(postData ? { 'Content-Length': Buffer.byteLength(postData) } : {})
      }
    };

    const req = http.request(options, (res) => {
      let body = '';
      res.on('data', chunk => body += chunk);
      res.on('end', () => {
        try {
          resolve({ status: res.statusCode, data: JSON.parse(body) });
        } catch (e) {
          resolve({ status: res.statusCode, body });
        }
      });
    });

    req.on('error', reject);
    if (postData) req.write(postData);
    req.end();
  });
}

async function runTests() {
  console.log('--- Verifying Admin Features ---');

  // 1. Submit a finance form with origin Main Page
  const subRes = await request('POST', '/api/submissions', {
    page: 'home',
    origin_page: 'Main Page',
    name: 'Rohit Kadam',
    email: 'rohit.kadam@example.com',
    phone: '+91 9123456789',
    service: 'Home Loan for Penthouse in Baner',
    slot: 'Monday 4:00 PM',
    message: 'Require ₹4.5 Cr balance transfer and top up'
  });
  console.log('1. Form submission creation:', subRes.status, subRes.data && subRes.data.success);
  const subId = subRes.data.submission.id;
  const targetPage = subRes.data.submission.page;
  console.log(`   Assigned page: ${targetPage} (Expected: finance)`);

  // 2. Query finance submissions to ensure it is in the finance section
  const finSubs = await request('GET', '/api/submissions?page=finance');
  const foundInFin = finSubs.data.submissions.some(s => s.id === subId);
  console.log('2. Submission visible in Finance section:', foundInFin);

  // 3. Edit submission via /api/submissions/update
  const updateRes = await request('POST', '/api/submissions/update', {
    id: subId,
    name: 'Rohit Kadam (VIP)',
    status: 'In Review',
    admin_notes: 'Spoke with client on phone, looking for 8.15% NRI rate.'
  });
  console.log('3. Editable submission update:', updateRes.status, updateRes.data && updateRes.data.success);

  // 4. Verify updated details
  const allSubs = await request('GET', '/api/submissions');
  const updatedItem = allSubs.data.submissions.find(s => s.id === subId);
  console.log('4. Verification of edited fields:', updatedItem.name === 'Rohit Kadam (VIP)' && updatedItem.status === 'In Review');

  // 5. Delete submission
  const delRes = await request('POST', '/api/submissions/delete', { id: subId });
  console.log('5. Deletion of submission:', delRes.status, delRes.data && delRes.data.success);

  const afterDel = await request('GET', '/api/submissions');
  const stillExists = afterDel.data.submissions.some(s => s.id === subId);
  console.log('6. Confirm deletion from database:', !stillExists);

  // 7. Test Admin dynamic item for Main Page
  const homeItemRes = await request('GET', '/api/admin/items?page=home');
  console.log('7. Dynamic items on Main Page:', homeItemRes.data.items.length > 0);

  console.log('--- ALL VERIFICATIONS COMPLETED ---');
}

runTests().catch(err => console.error('Test failed:', err));
