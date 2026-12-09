<script setup lang="ts">
import { ref, computed } from 'vue'
import { useAuth } from '../auth'
import { useDashboard } from '../store'
import type { Message } from '../i18n'
import RecoveryPanel from './RecoveryPanel.vue'
const auth=useAuth(),store=useDashboard()
const service=ref(''),password=ref(''),confirmed=ref(false),busy=ref(false),result=ref<Message|null>(null)
const services=computed(()=>auth.access?.restart_services??[])
const ready=computed(()=>!!auth.access?.agent_available&&services.value.includes(service.value)&&password.value.length>=12&&confirmed.value&&!busy.value)
async function restart(){
  if(!ready.value||!auth.access?.csrf)return
  const body={action:'restart',service:service.value,password:password.value,confirm:true}
  password.value='';confirmed.value=false;busy.value=true;result.value=null
  try{
    const response=await fetch('/api/admin/restart',{method:'POST',credentials:'same-origin',cache:'no-store',
      headers:{'Content-Type':'application/json','X-CSRF-Token':auth.access.csrf},body:JSON.stringify(body),signal:AbortSignal.timeout(90000)})
    const data=await response.json() as {result:string}
    result.value=data.result==='ok'&&response.ok?'restartOk':data.result==='unknown'?'restartUnknown':['limited','busy'].includes(data.result)?'restartBusy':'restartFailed'
  }catch{result.value='restartUnknown'}
  finally{busy.value=false;void store.refresh()}
}
</script>
<template>
  <section id="admin">
    <div class="section-head"><div><div class="eyebrow">05 / ADMINISTRATION</div><h2>{{ store.t('admin') }}</h2></div></div>
    <div class="metric admin-card">
      <p>{{ store.t('restartWarn') }}</p>
      <p v-if="!auth.access?.agent_available" role="status">{{ store.t('agentOffline') }}</p>
      <form @submit.prevent="restart">
        <label for="restart-service">{{ store.t('services') }}</label>
        <select id="restart-service" v-model="service" :disabled="busy"><option value="" disabled>—</option><option v-for="name in services" :key="name" :value="name">{{ name }}</option></select>
        <label for="restart-password">{{ store.t('password') }}</label>
        <input id="restart-password" v-model="password" type="password" autocomplete="current-password" required minlength="12" maxlength="512" :disabled="busy">
        <label class="confirm-restart"><input v-model="confirmed" type="checkbox" :disabled="busy"> {{ store.t('restartConfirm') }}</label>
        <button type="submit" :disabled="!ready">{{ store.t('restartService') }}</button>
      </form>
      <p v-if="result" role="status">{{ store.t(result) }}</p>
    </div>
  </section>
  <RecoveryPanel/>
</template>
