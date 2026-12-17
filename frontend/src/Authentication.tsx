import {ThemeControl} from './Appearance';
import {useState} from 'react';
import type React from 'react';
import {Logo} from './Brand';
import {cognito,saveSession} from './auth';
import type {Session} from './auth';

type Step='login'|'signup'|'confirm'|'forgot'|'reset';
function pendingSignup():{email:string;role:string}|null{
  try{const value=JSON.parse(sessionStorage.getItem('winteraid.pendingSignup')||'null');return value&&typeof value.email==='string'&&['DONOR','VOLUNTEER','SHELTER'].includes(value.role)?value:null}catch{return null}
}
export function Auth({onAuthenticated}:{onAuthenticated:(session:Session)=>void}){
  const [step,setStep]=useState<Step>(()=>pendingSignup()?'confirm':'login');
  const [email,setEmail]=useState(()=>pendingSignup()?.email||'');const [name,setName]=useState('');
  const [password,setPassword]=useState('');const [code,setCode]=useState('');
  const [role,setRole]=useState(()=>pendingSignup()?.role||'DONOR');const [show,setShow]=useState(false);
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [notice,setNotice]=useState('');
  function go(next:Step){setStep(next);setError('');setNotice('');setPassword('');setCode('')}
  async function submit(e:React.FormEvent){
    e.preventDefault();if(busy)return;setBusy(true);setError('');setNotice('');
    const username=email.trim().toLowerCase();
    try{
      if(step==='login'){
        const result=await cognito('InitiateAuth',{AuthFlow:'USER_PASSWORD_AUTH',AuthParameters:{USERNAME:username,PASSWORD:password}});
        if(!result.AuthenticationResult)throw new Error('This account needs coordinator assistance to finish sign-in.');
        onAuthenticated(saveSession(result.AuthenticationResult));setPassword('');
      }else if(step==='signup'){
        await cognito('SignUp',{Username:username,Password:password,UserAttributes:[{Name:'email',Value:username},{Name:'name',Value:name.trim()}],ClientMetadata:{role}});
        sessionStorage.setItem('winteraid.pendingSignup',JSON.stringify({email:username,role}));
        setPassword('');setStep('confirm');setNotice('Check your inbox for your WinterAid verification code.');
      }else if(step==='confirm'){
        await cognito('ConfirmSignUp',{Username:username,ConfirmationCode:code.trim(),ClientMetadata:{role}});
        sessionStorage.removeItem('winteraid.pendingSignup');
        setCode('');setStep('login');setNotice('Email verified. Sign in to continue.');
      }else if(step==='forgot'){
        await cognito('ForgotPassword',{Username:username});setStep('reset');setNotice('If an account exists, a reset code has been sent to its verified email.');
      }else{
        await cognito('ConfirmForgotPassword',{Username:username,ConfirmationCode:code.trim(),Password:password});
        setPassword('');setCode('');setStep('login');setNotice('Password updated. You can sign in now.');
      }
    }catch(e){const message=(e as Error).message;setError(message);if(message.toLowerCase().includes('not confirmed'))setStep('confirm')}
    finally{setBusy(false)}
  }
  async function resend(){
    if(busy)return;setBusy(true);setError('');
    try{await cognito('ResendConfirmationCode',{Username:email.trim().toLowerCase()});setNotice('A new code has been requested. Check your inbox and spam folder.')}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  const title=step==='signup'?'A little warmth starts with you.':step==='confirm'?'Check your inbox.':step==='forgot'?'Let’s get you back in.':step==='reset'?'Choose a new password.':'Welcome back.';
  return <main className="auth-page">
    <div className="auth-brand"><Logo/><div className="auth-story"><span className="eyebrow">SMALL ACTS. WARMER WINTERS.</span><h1>Bring warmth.<br/>Make it count.</h1><p>Give essentials, find a delivery, and keep winter relief moving—right from your phone.</p><div className="brand-illustration" aria-hidden="true"><div className="warmth-ring ring-one"/><div className="warmth-ring ring-two"/><div className="parcel"><span>+</span><i/></div><span className="spark spark-one">✦</span><span className="spark spark-two">✦</span></div><div className="auth-values"><span>Verified supplies</span><span>Clear handovers</span><span>People first</span></div></div><p className="brand-caption">Every resource. The right destination. At the right time.</p></div>
    <section className="auth-content"><div className="auth-mobile-brand"><Logo/></div><div className="auth-card">
      {(step==='login'||step==='signup')&&<div className="auth-tabs" role="tablist" aria-label="Account access"><button role="tab" aria-selected={step==='login'} className={step==='login'?'active':''} disabled={busy} onClick={()=>go('login')}>Sign in</button><button role="tab" aria-selected={step==='signup'} className={step==='signup'?'active':''} disabled={busy} onClick={()=>go('signup')}>Create account</button></div>}
      <span className="eyebrow">WINTERAID COMMUNITY</span><h2>{title}</h2><p className="auth-detail">{step==='signup'?'Join the people bringing winter essentials where they’re needed.':step==='confirm'?`Enter the code sent to ${email}.`:step==='forgot'?'Enter your account email to request a reset code.':step==='reset'?'Enter your email code and a new secure password.':'Sign in to continue your relief work.'}</p>
      {error&&<div className="alert" role="alert">{error}</div>}{notice&&<div className="notice" role="status">{notice}</div>}
      <form onSubmit={submit} className="auth-form">
        {step==='signup'&&<><label>Your name<input autoComplete="name" value={name} onChange={e=>setName(e.target.value)} required maxLength={80} placeholder="Your full name"/></label><label>I’m joining as<select value={role} onChange={e=>setRole(e.target.value)}><option value="DONOR">Donor</option><option value="VOLUNTEER">Volunteer</option><option value="SHELTER">Shelter representative</option></select></label>{role!=='SHELTER'&&<p className="field-help">Confirmed contributions earn role-specific points. Your shortened name appears on campaign leaderboards by default; you can hide your entry in Profile.</p>}{role!=='DONOR'&&<p className="field-help">A coordinator will review your membership before you access campaign operations.</p>}</>}
        <label>Email address<input type="email" autoComplete="username" inputMode="email" autoCapitalize="none" spellCheck={false} value={email} onChange={e=>setEmail(e.target.value)} required placeholder="you@example.com"/></label>
        {(step==='confirm'||step==='reset')&&<label>Verification code<input value={code} onChange={e=>setCode(e.target.value)} autoComplete="one-time-code" inputMode="numeric" required maxLength={12} placeholder="Enter your code"/></label>}
        {(step==='login'||step==='signup'||step==='reset')&&<label>{step==='reset'?'New password':'Password'}<div className="password-field"><input type={show?'text':'password'} autoComplete={step==='login'?'current-password':'new-password'} value={password} onChange={e=>setPassword(e.target.value)} required minLength={step==='login'?1:12} placeholder={step==='login'?'Enter your password':'Create a secure password'}/><button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>setShow(!show)}>{show?'Hide':'Show'}</button></div>{step!=='login'&&<span className="field-help">At least 12 characters, with upper and lowercase letters, a number and a symbol.</span>}</label>}
        {step==='login'&&<button className="text-button forgot-link" type="button" disabled={busy} onClick={()=>go('forgot')}>Forgot password?</button>}
        <button className="primary auth-submit" disabled={busy}>{busy?'Please wait…':step==='login'?'Sign in':step==='signup'?'Create my account':step==='confirm'?'Verify email':step==='forgot'?'Send reset code':'Update password'}<span aria-hidden="true">→</span></button>
      </form>
      {step==='confirm'&&<button className="text-button" disabled={busy} onClick={resend}>Resend verification code</button>}
      {step!=='login'&&step!=='signup'&&<button className="text-button" disabled={busy} onClick={()=>go('login')}>Back to sign in</button>}
      <ThemeControl/><p className="auth-note">Record only genuine supplies and requirements. Physical collection and receipt must be confirmed by the people making each handover.</p>
    </div><footer>WinterAid · A warmer winter, together.</footer></section>
  </main>
}
