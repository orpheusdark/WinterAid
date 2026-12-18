import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

const origin=process.env.WINTERAID_BROWSER_URL||'http://127.0.0.1:5173';
const chromium=process.env.WINTERAID_CHROMIUM||(process.platform==='win32'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':'chromium');
const profile=await mkdtemp(join(tmpdir(),'winteraid-browser-'));
const browser=spawn(chromium,['--headless=new','--no-first-run','--disable-extensions','--disable-background-networking','--remote-debugging-port=0',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));

try{
  const endpoint=await Promise.race([new Promise((resolve,reject)=>{
    let log='';browser.stderr.on('data',data=>{log+=data;const match=log.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(match)resolve(new URL(match[1]).host)});
    browser.once('error',reject);browser.once('exit',()=>reject(new Error('Chromium exited before connecting')));
  }),delay(10000).then(()=>{throw new Error('Chromium connection timed out')})]);
  const targets=await (await fetch(`http://${endpoint}/json/list`)).json();
  const socket=new WebSocket(targets.find(target=>target.type==='page').webSocketDebuggerUrl);
  await once(socket,'open');
  let id=0;const pending=new Map();
  socket.addEventListener('message',event=>{
    const response=JSON.parse(event.data);const request=pending.get(response.id);
    if(!request)return;
    pending.delete(response.id);
    if(response.error)request.reject(new Error(response.error.message));else request.resolve(response.result);
  });
  socket.addEventListener('close',()=>{for(const request of pending.values())request.reject(new Error('Chromium connection closed'))});
  const call=(method,params={})=>new Promise((resolve,reject)=>{
    const key=++id;pending.set(key,{resolve,reject});socket.send(JSON.stringify({id:key,method,params}));
  });
  async function evaluate(expression){
    const response=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(response.exceptionDetails)throw new Error(response.exceptionDetails.exception?.description||'Browser evaluation failed');
    return response.result.value;
  }
  async function waitFor(expression){
    for(let attempt=0;attempt<100;attempt++){
      if(await evaluate(expression))return;
      await delay(100);
    }
    throw new Error(`Timed out waiting for ${expression}\n${await evaluate('document.body.innerText.slice(0,1200)')}`);
  }
  const contains=value=>waitFor(`document.body.innerText.includes(${JSON.stringify(value)})`);
  const quote=value=>JSON.stringify(value);
  const visible=(selector,name)=>`Array.from(document.querySelectorAll(${quote(selector)})).find(node=>node.getClientRects().length&&(!${quote(name||'')}||node.textContent.trim().includes(${quote(name||'')})))`;
  async function click(selector,name){const match=visible(selector,name);await waitFor(`!!(${match})&&!(${match}).disabled`);await evaluate(`(${match}).click()`)}
  async function set(selector,value){
    const match=visible(selector);await waitFor(`!!(${match})`);
    await evaluate(`(()=>{const node=${match}; Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node),'value').set.call(node,${quote(value)});node.dispatchEvent(new Event(node.tagName==='SELECT'?'change':'input',{bubbles:true}))})()`);
  }
  const nav=name=>click('.mobile-nav button',name);
  const role=async(actor,title)=>{await set('select[aria-label="Demo role"]',actor);await contains(title)};
  const refresh=()=>evaluate(`document.dispatchEvent(new Event('visibilitychange'))`);
  const suffix=Date.now().toString(36);

  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  await call('Page.navigate',{url:origin});
  await waitFor(`!document.querySelector('#app-launch')`);
  await contains('Campaign home');

  // The local demo API owns all records created by this test.
  await click('.topbar-browse');await click('summary','Create a campaign');
  await set('input[name="name"]','Browser check '+suffix);
  await set('input[name="centerName"]','Collection point');
  await set('textarea[name="centerAddress"]','Verified public drop-off address');
  await click('input[name="centerChecked"]');
  await click('.campaign-create button','Create campaign');
  await waitFor(`document.querySelector('select[aria-label="Current campaign"]').value.startsWith('drive-')`);
  await contains('Campaign home');
  await set('select[aria-label="Current campaign"]','winter-demo');

  await role('demo-donor','Your giving home');
  await nav('Donate');
  await set('.donation-composer select','BLANKET');
  await set('.donation-composer input[type="text"],.donation-composer input:not([type])','Winter blanket '+suffix);
  await set('.donation-composer textarea','Clean and ready to give at the checked collection center.');
  await set('.donation-composer input[type="number"]','4');
  await click('.composer-actions button','Continue');
  await set('.donation-composer select','A');
  await click('.composer-actions button','Continue');
  await click('.composer-actions button','Post donation');
  await contains('Donation posted');
  await click('.posting-success button','View my donations');
  await contains('Winter blanket '+suffix);
  await click(`.donation-order-card .order-image[aria-label=${quote('View Winter blanket '+suffix)}]`);
  await click('dialog button','at the collection point');
  await contains('Checked in · waiting for the coordinator');
  await click('dialog [aria-label="Close details"]');

  await role('demo-shelter-x','Shelter home');
  await nav('Requests');
  await click('.shelter-requests button','Create request');
  await set('.new-request-form select[name="sku"]','BLANKET');
  await set('.new-request-form select[name="priority"]','CRITICAL');
  await set('.new-request-form input[name="qty"]','3');
  await click('.new-request-form button','Submit request');
  await contains('Critical');
  await click('.request-card summary','Blanket');
  await contains('Committed');
  await click('.request-filters button','Fulfilled');
  await contains('No requests match');

  await set('select[aria-label="Demo role"]','demo-coordinator');
  await waitFor(`document.querySelector('dialog[open] h2')?.textContent==='Donation receipt needs review'`);
  await contains('Winter blanket '+suffix);
  await set('dialog .inline-form input[name="accepted"]','4');
  await set('dialog .inline-form input[name="rejected"]','1');
  await click('dialog .inline-form button','Verify receipt');await contains('Accepted and rejected units must total 4 or fewer.');
  await set('dialog .inline-form input[name="rejected"]','0');
  await click('dialog .inline-form button','Verify receipt');
  await contains('Verified 4 items');
  await nav('Intake');
  await click('summary','Inventory transaction history');
  await contains('Before and after counts');
  await contains('Verified 4 items at collection center');
  await waitFor('!!document.querySelector(".custody-entry dd")');
  await nav('Home');await click('.role-action','Plan deliveries');
  await set('.allocation-config input','20');
  await click('.panel-head button','Generate plan');
  await contains('Up to 20 units');
  await click('.approve button','Approve plan');
  await contains('Allocation approved');

  await role('demo-volunteer-one','Volunteer home');
  await nav('Deliveries');
  await waitFor(`Array.from(document.querySelectorAll('.delivery-order-card')).some(card=>card.textContent.includes('Shelter X'))`);
  async function openShelterDelivery(title){
    const search=title?.replace('Delivery ','')||'Shelter X';
    const selector=`Array.from(document.querySelectorAll('.delivery-order-card')).find(card=>card.textContent.includes(${quote(search)}))`;
    await waitFor(`!!(${selector})`);
    await evaluate(`(${selector}).querySelector('.card-actions button').click()`);
    await waitFor('!!document.querySelector("dialog[open].detail-drawer")');
  }
  await openShelterDelivery();
  const deliveryTitle=await evaluate('document.querySelector("dialog h2").textContent');
  await click('dialog .step-toggle','Delivery planned');
  await click('dialog button','I can deliver this');
  await click('dialog button','Confirm assignment');
  await waitFor(`document.querySelector('.tracking-current h3')?.textContent==='Volunteer assigned'`);
  await click('dialog [aria-label="Close details"]');

  await set('select[aria-label="Demo role"]','demo-coordinator');
  await waitFor(`!!document.querySelector('dialog[open] .pickup-review')`);
  assert.equal(await evaluate('document.querySelector("dialog h2").textContent'),deliveryTitle);
  await click('dialog button','Decline pickup');
  await set('dialog .pickup-review textarea','Volunteer cannot collect the full batch');
  await click('dialog button','Decline and reopen');
  await waitFor(`document.querySelector('.tracking-current h3')?.textContent==='Delivery planned'`);
  await click('dialog [aria-label="Close details"]');
  await role('demo-volunteer-one','Volunteer home');
  await contains('Volunteer cannot collect the full batch');
  await nav('Deliveries');await openShelterDelivery(deliveryTitle);
  await click('dialog button','I can deliver this');await click('dialog button','Confirm assignment');
  await waitFor(`document.querySelector('.tracking-current h3')?.textContent==='Volunteer assigned'`);
  await click('dialog [aria-label="Close details"]');
  await set('select[aria-label="Demo role"]','demo-coordinator');
  await waitFor(`!!document.querySelector('dialog[open] .pickup-review')`);
  await click('dialog button','Confirm pickup');
  await waitFor(`document.querySelector('.tracking-current h3')?.textContent==='On the way'`);
  await click('dialog [aria-label="Close details"]');

  await set('select[aria-label="Demo role"]','demo-volunteer-one');
  await waitFor(`document.querySelector('dialog[open] .tracking-current h3')?.textContent==='On the way'`);
  await click('dialog button','I have arrived');await waitFor(`document.querySelector('.tracking-current h3')?.textContent==='At the handover point'`);
  if(process.env.WINTERAID_TEST_HANDOVER_QR==='1'){
    await waitFor(`document.querySelector('dialog .qr-handover')?.textContent.includes('Scan shelter QR')`);
    await click('dialog [aria-label="Close details"]');
    await set('select[aria-label="Demo role"]','demo-shelter-x');
    await waitFor(`!!document.querySelector('dialog[open] .handover-qr svg')`);
    assert.equal(await evaluate('document.querySelector("dialog h2").textContent'),deliveryTitle);
    const svg=await evaluate("document.querySelector('.handover-qr svg').outerHTML");
    const picture=svg.includes('xmlns=')?svg:svg.replace('<svg','<svg xmlns="http://www.w3.org/2000/svg"');
    await call('Page.reload');
    await contains('Campaign home');
    await set('select[aria-label="Demo role"]','demo-volunteer-one');
    await waitFor(`document.querySelector('dialog .qr-handover')?.textContent.includes('Scan shelter QR')`);
    await evaluate(`(()=>{
      navigator.mediaDevices.getUserMedia=async()=>{
        const image=new Image();image.src='data:image/svg+xml,'+encodeURIComponent(${quote(picture)});await image.decode();
        const canvas=document.createElement('canvas');canvas.width=400;canvas.height=400;
        const context=canvas.getContext('2d');const stream=canvas.captureStream(8);
        const timer=setInterval(()=>{
          if(!stream.active){clearInterval(timer);return}
          context.fillStyle='white';context.fillRect(0,0,400,400);context.drawImage(image,52,52,296,296);
        },100);
        return stream;
      };
    })()`);
    await click('dialog button','Scan shelter QR');
    await waitFor(`document.querySelector('dialog[open] .verified-label')?.textContent.includes('handover verified')`);
    await click('dialog [aria-label="Close details"]');
    await set('select[aria-label="Demo role"]','demo-shelter-x');
    await waitFor(`document.querySelector('dialog[open] .verified-label')?.textContent.includes('handover verified')`);
    console.log('PASS: the actual QR decoder verifies a scanned shelter credential, both handover drawers open automatically, and the shelter can confirm separately.');
  }else{
    await click('dialog [aria-label="Close details"]');
    await set('select[aria-label="Demo role"]','demo-shelter-x');
    await waitFor(`document.querySelector('dialog[open] h2')?.textContent===${quote(deliveryTitle)}`);
  }
  assert.equal(await evaluate('document.querySelector("dialog h2").textContent'),deliveryTitle);
  await click('dialog button','Confirm exact receipt');await click('dialog button','Confirm receipt');
  await waitFor(`document.querySelector('.tracking-current h3')?.textContent==='Receipt confirmed'`);
  await click('dialog [aria-label="Close details"]');

  await role('demo-volunteer-one','Volunteer home');
  await click('summary[aria-label="Account menu"]');await click('.account-popover button','Profile and preferences');
  await contains('Contribution certificate');
  const downloads=await mkdtemp(join(profile,'downloads-'));
  await call('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await click('.profile-certification button','Download certificate');
  let certificate;
  for(let attempt=0;attempt<70;attempt++){
    certificate=await readFile(join(downloads,'Volunteer 1 - WinterAid Certificate.pdf')).catch(()=>undefined);
    if(certificate)break;
    await delay(100);
  }
  assert(certificate?.subarray(0,5).toString()==='%PDF-','Expected the browser to download an actual certificate PDF');

  await role('demo-donor','Your giving home');await nav('Chats');
  await click('.chat-list-row','Coordinator');
  await waitFor('!!document.querySelector(".chat-thread-open")');
  await set('.message-compose textarea','Browser test '+suffix);
  await click('.message-compose button','Send');
  await contains('Browser test '+suffix);
  await click('.chat-back','All chats');
  await click('[aria-label^="Notifications"]');await contains('Campaign announcements');
  await nav('Leaderboard');await contains('Donor leaderboard');
  await set('.board-controls input','NoMatchingDonor');
  await contains('No visible contributors match');
  await click('summary[aria-label="Account menu"]');await click('.account-popover button','Profile and preferences');
  await contains('Contribution calendar');
  await waitFor(`!!document.querySelector('select[aria-label="Contribution year"]')&&!!document.querySelector('.contribution-grid [title]')`);
  assert(await evaluate(`document.documentElement.scrollWidth<=innerWidth&&document.querySelector('.contribution-grid').textContent.includes('Dec')`));
  assert(!await evaluate(`document.body.innerText.includes('Seasonal snowfall')`),'Snowfall should use the developer default without a user control');
  await click('.topbar-theme summary');await click('.theme-popover button','Dark');
  await waitFor(`document.documentElement.dataset.color==='dark'`);
  await call('Page.reload');await contains('Campaign home');
  await waitFor(`document.documentElement.dataset.color==='dark'&&!!document.querySelector('.seasonal-snowfall')`);
  await click('.topbar-theme summary');await click('.theme-popover button','Light');
  await waitFor(`document.documentElement.dataset.color==='light'`);
  await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'dark'},{name:'prefers-reduced-motion',value:'reduce'}]});
  await click('.topbar-theme summary');await click('.theme-popover button','System');
  await waitFor(`document.documentElement.dataset.theme==='system'&&document.documentElement.dataset.color==='dark'`);
  await call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
  await click('button[aria-label="Find in WinterAid"]');
  await set('.command-palette input','zzzzzzzz');
  await contains('No matching destinations');
  await set('.command-palette input','Plan deliveries');
  await click('.command-palette button','Plan deliveries');
  await contains('Allocate available stock');

  console.log('PASS: campaign switching, intake and inventory history, shelter requests, bounded allocation, claim, pickup, tracking, receipt, messaging, leaderboard, profile, saved theme and command search.');
  const authOrigin=process.env.WINTERAID_AUTH_BROWSER_URL;
  if(authOrigin){
    await call('Page.addScriptToEvaluateOnNewDocument',{source:`(()=>{
      if(location.origin!==${quote(authOrigin)})return;
      const nativeFetch=window.fetch.bind(window);
      window.testCognitoCalls=[];
      window.fetch=(url,options)=>{
        if(typeof url!=='string'||!url.startsWith('https://cognito-idp.'))return nativeFetch(url,options);
        const action=options.headers['X-Amz-Target'].split('.').at(-1);
        window.testCognitoCalls.push(action);
        const success=()=>Promise.resolve(new Response('{}',{status:200}));
        if(action!=='InitiateAuth')return success();
        if(window.testCognitoCalls.filter(item=>item==='InitiateAuth').length===1)return Promise.resolve(new Response(JSON.stringify({message:'Incorrect email or password.'}),{status:400}));
        return Promise.resolve(new Response(JSON.stringify({AuthenticationResult:{AccessToken:'synthetic-session',RefreshToken:'synthetic-refresh',ExpiresIn:3600}}),{status:200}));
      };
    })()`});
    const output=process.env.WINTERAID_AUTH_CAPTURE_DIR;
    if(output)await mkdir(output,{recursive:true});
    for(const theme of ['light','dark']){
      await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]});
      for(const width of [390,1440]){
        await call('Emulation.setDeviceMetricsOverride',{width,height:width===390?844:900,deviceScaleFactor:1,mobile:width===390});
        await call('Page.navigate',{url:authOrigin});
        await waitFor(`document.documentElement.dataset.color===${quote(theme)}&&!document.querySelector('#app-launch')&&!!document.querySelector('.auth-card h1')`);
        assert.equal(await evaluate('document.documentElement.scrollWidth <= innerWidth'),true);
        if(width===390)assert.equal(await evaluate(`document.querySelector('.auth-card').getBoundingClientRect().width>=innerWidth*.9`),true);
        if(output){const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(join(output,`sign-in-${theme}-${width}.png`),Buffer.from(shot.data,'base64'))}
      }
    }
    await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await set('input[type="email"]','tester@example.test');
    await set('input[type="password"]','Synthetic-Password-1');
    await click('.password-field button','Show');
    assert.equal(await evaluate(`document.querySelector('.password-field input').type`),'text');
    assert(!await evaluate(`document.querySelector('.auth-card')?.textContent.includes('Color theme')`));
    await click('.auth-submit','Sign in');await contains('Incorrect email or password.');
    await click('.auth-tabs button','Create account');
    await set('input[autocomplete="name"]','Browser Tester');
    await set('.password-field input','Synthetic-Password-1');
    await click('.auth-submit','Create my account');await contains('Check your inbox.');
    await set('input[autocomplete="one-time-code"]','123456');
    await click('.auth-submit','Verify email');await contains('Email verified.');
    await click('.forgot-link','Forgot password');await click('.auth-submit','Send reset code');
    await set('input[autocomplete="one-time-code"]','123456');await set('.password-field input','Synthetic-Password-2');
    await click('.auth-submit','Update password');await contains('Password updated.');
    await set('.password-field input','Synthetic-Password-2');await click('.auth-submit','Sign in');
    await waitFor(`!!sessionStorage.getItem('winteraid.session')`);
    assert.deepEqual(await evaluate('window.testCognitoCalls'),['InitiateAuth','SignUp','ConfirmSignUp','ForgotPassword','ConfirmForgotPassword','InitiateAuth']);
    console.log('PASS: sign-in validation and errors, password visibility, signup, verification, reset and session persistence with synthetic Cognito responses.');
  }
  socket.close();
}finally{
  if(browser.exitCode===null){browser.kill();await Promise.race([once(browser,'exit'),delay(1500)])}
  if(profile.startsWith(join(tmpdir(),'winteraid-browser-')))await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250}).catch(()=>{});
}
