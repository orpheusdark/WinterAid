export type Session = {accessToken:string;refreshToken:string;expiresAt:number};
const storageKey='winteraid.session';
export async function cognito(action:string,body:Record<string,unknown>,includeClient=true){
  const region=import.meta.env.VITE_AWS_REGION;
  if(!region||!import.meta.env.VITE_COGNITO_CLIENT_ID)throw new Error('Sign-in is being configured. Please try again shortly.');
  const response=await fetch(`https://cognito-idp.${region}.amazonaws.com/`,{
    method:'POST',headers:{'Content-Type':'application/x-amz-json-1.1','X-Amz-Target':'AWSCognitoIdentityProviderService.'+action},
    body:JSON.stringify({...(includeClient?{ClientId:import.meta.env.VITE_COGNITO_CLIENT_ID}:{}),...body})
  });
  const data=await response.json();
  if(!response.ok)throw new Error(data.message||'Unable to complete this request. Please try again.');
  return data;
}
export function saveSession(auth:{AccessToken:string;RefreshToken?:string;ExpiresIn:number},refreshToken=''):Session{
  const session={accessToken:auth.AccessToken,refreshToken:auth.RefreshToken||refreshToken,expiresAt:Date.now()+auth.ExpiresIn*1000};
  sessionStorage.setItem(storageKey,JSON.stringify(session));return session;
}
export function clearSession(){sessionStorage.removeItem(storageKey)}
export async function restoreSession():Promise<Session|null>{
  try{
    const raw=sessionStorage.getItem(storageKey);if(!raw)return null;
    const session=JSON.parse(raw) as Session;
    if(session.expiresAt>Date.now()+60000)return session;
    return await renewSession(session);
  }catch{clearSession();return null}
}
export async function renewSession(session:Session):Promise<Session>{
  const data=await cognito('InitiateAuth',{AuthFlow:'REFRESH_TOKEN_AUTH',AuthParameters:{REFRESH_TOKEN:session.refreshToken}});
  return saveSession(data.AuthenticationResult,session.refreshToken);
}
