import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
interface Access {enabled:boolean;configured:boolean;authenticated:boolean;csrf:string|null;admin_enabled?:boolean;agent_available?:boolean;restart_services?:string[]}
function parse(value:unknown):Access {
  if (!value || typeof value !== 'object') throw Error('Invalid session')
  const v=value as Record<string,unknown>
  if(typeof v.enabled!=='boolean'||typeof v.configured!=='boolean'||typeof v.authenticated!=='boolean'||!(v.csrf===null||typeof v.csrf==='string')) throw Error('Invalid session')
  if (v.restart_services !== undefined && (!Array.isArray(v.restart_services) || !v.restart_services.every(s => typeof s === 'string'))) throw Error('Invalid service list')
  return v as unknown as Access
}
async function request(path:string,init:RequestInit={}) {
  return fetch('/api/auth/'+path,{...init,credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(10000)})
}
export const useAuth = defineStore('auth',()=>{
  const access=ref<Access|null>(null), busy=ref(false), error=ref<'authInvalid'|'authRate'|'authUnavailable'|null>(null)
  const allowed=computed(()=>access.value!==null&&(!access.value.enabled||(access.value.configured&&access.value.authenticated)))
  async function check(){
    if(busy.value)return
    busy.value=true
    try{
      const response=await request('session')
      if(!response.ok&&response.status!==503)throw Error()
      access.value=parse(await response.json());error.value=null
    }catch{access.value=null;error.value='authUnavailable'}
    finally{busy.value=false}
  }
  async function login(password:string){
    if(busy.value)return
    busy.value=true;error.value=null
    try{
      const response=await request('login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password})})
      if(response.status===401){error.value='authInvalid';return}
      if(response.status===429){error.value='authRate';return}
      if(!response.ok)throw Error()
      access.value=parse(await response.json())
    }catch{error.value='authUnavailable'}
    finally{busy.value=false}
  }
  async function logout(){
    if(busy.value||!access.value?.csrf)return
    busy.value=true;error.value=null
    try{
      const response=await request('logout',{method:'POST',headers:{'X-CSRF-Token':access.value.csrf}})
      if(!response.ok)throw Error()
      access.value=parse(await response.json())
    }catch{access.value=null;error.value='authUnavailable'}
    finally{busy.value=false}
  }
  return {access,busy,error,allowed,check,login,logout}
})
