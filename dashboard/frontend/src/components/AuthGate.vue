<script setup lang="ts">
import { ref } from 'vue'
import { useAuth } from '../auth'
import { useDashboard } from '../store'
const auth=useAuth(),store=useDashboard(),password=ref('')
async function submit(){
  const value=password.value
  password.value=''
  await auth.login(value)
}
</script>
<template>
  <main class="auth-gate">
    <div class="metric auth-card">
      <h1>{{ store.t('loginTitle') }}</h1>
      <select v-model="store.locale" aria-label="Idioma / Language"><option value="pt-BR">Português</option><option value="en">English</option></select>
      <p v-if="!auth.access && !auth.error" role="status">{{ store.t('authLoading') }}</p>
      <p v-if="auth.access && !auth.access.configured" role="status">{{ store.t('authMissing') }}</p>
      <form v-if="auth.access?.enabled && auth.access.configured" @submit.prevent="submit">
        <label for="dashboard-password">{{ store.t('password') }}</label>
        <input id="dashboard-password" v-model="password" type="password" autocomplete="current-password" required minlength="12" maxlength="512">
        <button type="submit" :disabled="auth.busy">{{ store.t('signIn') }}</button>
      </form>
      <p v-if="auth.error" role="alert">{{ store.t(auth.error) }}</p>
      <button v-if="!auth.access || !auth.access.configured" :disabled="auth.busy" @click="auth.check()">{{ store.t('retry') }}</button>
    </div>
  </main>
</template>
