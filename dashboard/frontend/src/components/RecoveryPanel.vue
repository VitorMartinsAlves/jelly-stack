<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useAuth } from '../auth'
const auth=useAuth()
type Snapshot={name:string;bytes:number}
type Job={action:string;target:string;result:string}
const state=ref<{job:Job|null;snapshots:Snapshot[];settings:Record<string,string>}>({job:null,snapshots:[],settings:{}})
const action=ref('backup'),target=ref(''),password=ref(''),confirm=ref(false),busy=ref(false),message=ref('')
const running=computed(()=>['accepted','running'].includes(state.value.job?.result??''))
let timer:number|undefined
async function refresh(){try{const r=await fetch('/api/admin/recovery',{cache:'no-store',signal:AbortSignal.timeout(5000)});if(r.ok)state.value=await r.json()}catch{/* dashboard may be offline during recovery */}}
async function submit(){
  if(!auth.access?.csrf||!confirm.value||busy.value||running.value)return
  const data={action:action.value,service:action.value==='restore'?target.value:'',password:password.value,confirm:true}
  password.value='';confirm.value=false;busy.value=true;message.value=''
  try{const r=await fetch('/api/admin/recovery',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':auth.access.csrf},body:JSON.stringify(data),signal:AbortSignal.timeout(15000)});const body=await r.json();message.value=body.result==='accepted'?'Aceito / Accepted. Consulte o estado / Check status.':'Recusado / Rejected: '+body.result}
  catch{message.value='Resultado desconhecido / Unknown outcome. Check status before retry.'}
  finally{busy.value=false;await refresh()}
}
onMounted(()=>{void refresh();timer=window.setInterval(refresh,5000)})
onUnmounted(()=>window.clearInterval(timer))
</script>
<template><section id="recovery"><h2>Backups &amp; Recovery</h2><div class="metric admin-card">
  <p>Backup, update and restore may interrupt all services. Backups exclude media. Re-authentication is required.</p>
  <p v-if="state.job" role="status">{{state.job.action}} · {{state.job.target}} · {{state.job.result}}</p>
  <form @submit.prevent="submit">
    <label for="recovery-action">Operation</label><select id="recovery-action" v-model="action"><option value="backup">Create backup</option><option value="update">Update (automatic rollback on failure)</option><option value="restore">Restore snapshot</option></select>
    <template v-if="action==='restore'"><label for="snapshot">Snapshot</label><select id="snapshot" v-model="target" required><option value="">—</option><option v-for="item in state.snapshots" :key="item.name" :value="item.name">{{item.name}}</option></select></template>
    <label for="recovery-password">Password</label><input id="recovery-password" type="password" autocomplete="current-password" v-model="password" required minlength="12" maxlength="512">
    <label class="confirm-restart"><input type="checkbox" v-model="confirm"> I confirm service interruption and, for restore, replacement of current configuration.</label>
    <button :disabled="busy||running||!confirm||password.length<12||!auth.access?.agent_available">Execute</button>
  </form><p role="status">{{message}}</p><h3>Local snapshots</h3><p v-for="item in state.snapshots" :key="item.name">{{item.name}} · {{(item.bytes/1048576).toFixed(1)}} MiB</p>
  <h3>Current stack settings (read-only)</h3><p v-for="(value,key) in state.settings" :key="key">{{key}}: {{value}}</p>
</div></section></template>
