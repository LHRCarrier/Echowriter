<script lang="ts" setup>
import { reactive, ref, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'

const isRegister = ref(false)
const showPassword = ref(false)
const showConfirmPassword = ref(false)
const rememberMe = ref(false)

const registerData = reactive({
    username: '',
    password: '',
    confirmPassword: '',
})

const checkRePassword = (rule: any, value: string, callback: any) => {
    if (value === '') {
        callback(new Error("请再次输入密码"))
    } else if (value !== registerData.password) {
        callback(new Error("两次输入密码不一致!"))
    } else {
        callback()
    }
}

const rules = {
    password: [
        { required: true, message: "请输入密码", trigger: "blur" },
        { min: 3, max: 16, message: "密码长度必须在3-16个字符之间", trigger: "blur" },
    ],
    confirmPassword: [
        { required: true, message: "请再次输入密码", trigger: "blur" },
        { validator: checkRePassword, trigger: "blur" }
    ],
    username: [
        { required: true, message: "请输入用户名", trigger: "blur" },
        { min: 3, max: 16, message: "用户名长度必须在3-16个字符之间", trigger: "blur" },
    ],
}

import { useUserTokenStore } from '../stores/token'
const tokenStore = useUserTokenStore()

import { userRegisterService, userLoginService } from '/src/api/user.js'
import { useRouter } from 'vue-router'
const router = useRouter()

const handleRegister = async () => {
    let result = await userRegisterService(registerData)
    ElMessage.success(result.msg ? result.msg : "注册成功！")
}

const handleLogin = async () => {
    let result = await userLoginService(registerData)
    tokenStore.setToken(result.data.token)
    if (result.code === 0) {
        ElMessage.success(result.msg ? result.msg : "登录成功！")
    } else {
        ElMessage.error(result.msg ? result.msg : "登录失败! ")
    }
    router.push('/')
}

const clearRegisterData = () => {
    registerData.username = ''
    registerData.password = ''
    registerData.confirmPassword = ''
    showPassword.value = false
    showConfirmPassword.value = false
}

// 深色模式
const isDark = ref(false)

const toggleTheme = () => {
    isDark.value = !isDark.value
}

const applyTheme = (dark: boolean) => {
    document.documentElement.classList.toggle('dark', dark)
    localStorage.setItem('theme', dark ? 'dark' : 'light')
}

onMounted(() => {
    const saved = localStorage.getItem('theme')
    isDark.value = saved === 'dark' || (!saved && window.matchMedia('(prefers-color-scheme: dark)').matches)
    applyTheme(isDark.value)
})

watch(isDark, applyTheme)

interface Cubelet { x: number; y: number; z: number }
const cubelets: Cubelet[] = []
for (let x = -1; x <= 1; x++)
    for (let y = -1; y <= 1; y++)
        for (let z = -1; z <= 1; z++)
            cubelets.push({ x, y, z })
</script>

<template>
    <div class="login-page" :class="{ dark: isDark }">
        <!-- 深色模式切换 -->
        <button class="theme-toggle" @click="toggleTheme" :title="isDark ? '切换浅色模式' : '切换深色模式'">
            <!-- 太阳图标 -->
            <svg v-if="isDark" class="theme-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="5"/>
                <line x1="12" y1="1" x2="12" y2="3"/>
                <line x1="12" y1="21" x2="12" y2="23"/>
                <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/>
                <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/>
                <line x1="1" y1="12" x2="3" y2="12"/>
                <line x1="21" y1="12" x2="23" y2="12"/>
                <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/>
                <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>
            </svg>
            <!-- 月亮图标 -->
            <svg v-else class="theme-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>
            </svg>
        </button>

        <!-- 3D 魔方 + 光晕 -->
        <div class="cube-stage">
            <div class="cube-glow"></div>
            <div class="cube-shadow-ground"></div>
            <div class="cube-assembly">
                <div
                    v-for="(c, i) in cubelets"
                    :key="i"
                    class="cubelet"
                    :style="{
                        '--tx': c.x * 33 + 'px',
                        '--ty': c.y * 33 + 'px',
                        '--tz': c.z * 33 + 'px',
                    }"
                >
                    <div class="cubelet-face front" :class="{ hidden: c.z !== 1 }"></div>
                    <div class="cubelet-face back" :class="{ hidden: c.z !== -1 }"></div>
                    <div class="cubelet-face right" :class="{ hidden: c.x !== 1 }"></div>
                    <div class="cubelet-face left" :class="{ hidden: c.x !== -1 }"></div>
                    <div class="cubelet-face top" :class="{ hidden: c.y !== -1 }"></div>
                    <div class="cubelet-face bottom" :class="{ hidden: c.y !== 1 }"></div>
                </div>
            </div>
        </div>

        <!-- 登录卡片 -->
        <div class="auth-card">
            <!-- Tab 切换 + 滑动指示器 -->
            <div class="tabs">
                <button class="tab" :class="{ active: !isRegister }" @click="isRegister = false">登录</button>
                <button class="tab" :class="{ active: isRegister }" @click="isRegister = true">注册</button>
                <div class="tab-slider" :class="{ right: isRegister }"></div>
            </div>

            <!-- 欢迎文案 -->
            <h1 class="welcome">{{ isRegister ? 'Create Account' : 'Welcome Back!' }}</h1>
            <p class="subtitle">Please enter your details</p>

            <!-- 表单容器 + 过渡动画 -->
            <div class="form-wrapper">
                <Transition name="form-switch" mode="out-in">
                    <!-- 登录表单 -->
                    <form v-if="!isRegister" key="login" class="auth-form" @submit.prevent="handleLogin">
                        <div class="input-group">
                            <svg class="input-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                                <circle cx="12" cy="8" r="4"/>
                                <path d="M20 21a8 8 0 1 0-16 0"/>
                            </svg>
                            <input
                                v-model="registerData.username"
                                type="text"
                                placeholder="请输入用户名"
                                autocomplete="username"
                                required
                            />
                        </div>
                        <div class="input-group">
                            <svg class="input-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                                <rect x="3" y="11" width="18" height="11" rx="2"/>
                                <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                            </svg>
                            <input
                                v-model="registerData.password"
                                :type="showPassword ? 'text' : 'password'"
                                placeholder="请输入密码"
                                autocomplete="current-password"
                                required
                            />
                            <button type="button" class="eye-btn" @click="showPassword = !showPassword" tabindex="-1">
                                <svg v-if="!showPassword" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                                    <circle cx="12" cy="12" r="3"/>
                                </svg>
                                <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/>
                                    <line x1="1" y1="1" x2="23" y2="23"/>
                                </svg>
                            </button>
                        </div>

                        <div class="options-row">
                            <label class="remember">
                                <span class="check-box" :class="{ checked: rememberMe }">
                                    <svg v-if="rememberMe" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--color-check-mark)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
                                        <polyline points="20 6 9 17 4 12"/>
                                    </svg>
                                </span>
                                <input type="checkbox" v-model="rememberMe" />
                                <span class="remember-text">Remember for 30 days</span>
                            </label>
                            <a href="#" class="link" @click.prevent="isRegister = true">Sign Up Now</a>
                        </div>

                        <button type="submit" class="btn-primary">Sign In</button>
                    </form>

                    <!-- 注册表单 -->
                    <form v-else key="register" class="auth-form" @submit.prevent="handleRegister">
                        <div class="input-group">
                            <svg class="input-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                                <circle cx="12" cy="8" r="4"/>
                                <path d="M20 21a8 8 0 1 0-16 0"/>
                            </svg>
                            <input
                                v-model="registerData.username"
                                type="text"
                                placeholder="请输入用户名"
                                autocomplete="username"
                                required
                            />
                        </div>
                        <div class="input-group">
                            <svg class="input-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                                <rect x="3" y="11" width="18" height="11" rx="2"/>
                                <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                            </svg>
                            <input
                                v-model="registerData.password"
                                :type="showPassword ? 'text' : 'password'"
                                placeholder="请输入密码"
                                autocomplete="new-password"
                                required
                            />
                            <button type="button" class="eye-btn" @click="showPassword = !showPassword" tabindex="-1">
                                <svg v-if="!showPassword" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                                    <circle cx="12" cy="12" r="3"/>
                                </svg>
                                <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/>
                                    <line x1="1" y1="1" x2="23" y2="23"/>
                                </svg>
                            </button>
                        </div>
                        <div class="input-group">
                            <svg class="input-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                                <rect x="3" y="11" width="18" height="11" rx="2"/>
                                <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                            </svg>
                            <input
                                v-model="registerData.confirmPassword"
                                :type="showConfirmPassword ? 'text' : 'password'"
                                placeholder="请再次输入密码"
                                autocomplete="new-password"
                                required
                            />
                            <button type="button" class="eye-btn" @click="showConfirmPassword = !showConfirmPassword" tabindex="-1">
                                <svg v-if="!showConfirmPassword" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                                    <circle cx="12" cy="12" r="3"/>
                                </svg>
                                <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/>
                                    <line x1="1" y1="1" x2="23" y2="23"/>
                                </svg>
                            </button>
                        </div>

                        <button type="submit" class="btn-primary">Sign Up</button>
                        <button type="button" class="btn-text" @click="isRegister = false; clearRegisterData()">I'm already a member. Sign in</button>
                    </form>
                </Transition>
            </div>

            <!-- 页脚标语 -->
            <p class="footer-slogan">Tech Otakus Save The World</p>
        </div>
    </div>
</template>

<style lang="scss" scoped>
/* ========== CSS 变量 — 浅色模式（默认） ========== */
.login-page {
    --color-bg: #f8f8f8;
    --color-card-bg: #fff;
    --color-text-primary: #1a1a1a;
    --color-text-secondary: #6b7280;
    --color-text-muted: #9ca3af;
    --color-border: #e5e7eb;
    --color-input-bg: #f9fafb;
    --color-input-focus-bg: #fff;
    --color-accent: #1a1a1a;
    --color-accent-hover: #333;
    --color-btn-text: #fff;
    --color-checkbox-bg: #fff;
    --color-check-mark: #fff;
    --color-cube-front: #4a4a4a;
    --color-cube-back: #2a2a2a;
    --color-cube-right: #3d3d3d;
    --color-cube-left: #333;
    --color-cube-top: #555;
    --color-cube-bottom: #222;
    --color-cube-hidden: #1a1a1a;
    --color-glow: rgba(0, 0, 0, 0.08);
    --color-card-shadow1: rgba(0, 0, 0, 0.05);
    --color-card-shadow2: rgba(0, 0, 0, 0.06);
    --color-input-focus-ring: rgba(0, 0, 0, 0.06);
    --color-btn-shadow: rgba(0, 0, 0, 0.15);
    --color-footer: #d5d5d5;
    --color-theme-btn-bg: rgba(0, 0, 0, 0.04);
    --color-theme-btn-hover: rgba(0, 0, 0, 0.08);
    --shadow-contact: rgba(0, 0, 0, 0.7);
    --shadow-penumbra: rgba(0, 0, 0, 0.18);
    --shadow-ambient: rgba(0, 0, 0, 0.06);

    /* 深色模式 */
    &.dark {
        --color-bg: #111;
        --color-card-bg: #1c1c1c;
        --color-text-primary: #eee;
        --color-text-secondary: #999;
        --color-text-muted: #666;
        --color-border: #333;
        --color-input-bg: #262626;
        --color-input-focus-bg: #2a2a2a;
        --color-accent: #eee;
        --color-accent-hover: #ccc;
        --color-btn-text: #1a1a1a;
        --color-checkbox-bg: #2a2a2a;
        --color-check-mark: #1a1a1a;
        --color-cube-front: #808080;
        --color-cube-back: #4d4d4d;
        --color-cube-right: #6e6e6e;
        --color-cube-left: #5c5c5c;
        --color-cube-top: #949494;
        --color-cube-bottom: #3d3d3d;
        --color-cube-hidden: #2a2a2a;
        --color-glow: rgba(255, 255, 255, 0.05);
        --color-card-shadow1: rgba(0, 0, 0, 0.4);
        --color-card-shadow2: rgba(0, 0, 0, 0.5);
        --color-input-focus-ring: rgba(255, 255, 255, 0.06);
        --color-btn-shadow: rgba(0, 0, 0, 0.4);
        --color-footer: #444;
        --color-theme-btn-bg: rgba(255, 255, 255, 0.06);
        --color-theme-btn-hover: rgba(255, 255, 255, 0.12);
        --shadow-contact: rgba(255, 255, 255, 0.2);
        --shadow-penumbra: rgba(0, 0, 0, 0.35);
        --shadow-ambient: rgba(0, 0, 0, 0.12);
    }

    /* ========== 全局平滑过渡 ========== */
    *,
    *::before,
    *::after {
        transition:
            background-color 0.35s ease,
            color 0.35s ease,
            border-color 0.35s ease,
            box-shadow 0.35s ease;
    }

    /* 排除不需要过渡的属性 */
    .cube-assembly,
    .cubelet,
    .cubelet-face {
        transition: background-color 0.35s ease;
    }
}

/* ========== 页面容器 ========== */
.login-page {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    background: var(--color-bg);
    padding: 40px 20px;
    gap: 28px;
    position: relative;
}

/* ========== 深色模式切换按钮 ========== */
.theme-toggle {
    position: fixed;
    top: 24px;
    right: 24px;
    width: 40px;
    height: 40px;
    border-radius: 50%;
    border: none;
    background: var(--color-theme-btn-bg);
    color: var(--color-text-secondary);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 100;
    backdrop-filter: blur(8px);

    &:hover {
        background: var(--color-theme-btn-hover);
        color: var(--color-text-primary);
    }

    .theme-icon {
        display: block;
    }
}

/* ========== 3D 魔方区域 ========== */
.cube-stage {
    position: relative;
    width: 130px;
    height: 130px;
    display: flex;
    align-items: center;
    justify-content: center;
}

.cube-glow {
    position: absolute;
    inset: 5%;
    border-radius: 50%;
    background: radial-gradient(circle, var(--color-glow) 0%, transparent 70%);
    animation: pulseGlow 4s ease-in-out infinite;
}

/* 地面阴影 — 光源从正上方垂直照射，阴影落在立方体正下方 */
.cube-shadow-ground {
    position: absolute;
    top: 50%;
    left: 50%;
    width: 120px;
    height: 14px;
    margin-left: -60px;
    margin-top: 70px;
    border-radius: 50%;
    background: var(--shadow-contact);
    filter: blur(2px);
    pointer-events: none;
    z-index: 0;
}

@keyframes pulseGlow {
    0%, 100% { opacity: 0.6; transform: scale(0.9); }
    50%      { opacity: 1; transform: scale(1.15); }
}

.cube-assembly {
    width: 99px;
    height: 99px;
    position: relative;
    transform-style: preserve-3d;
    animation: rotateCube 12s ease-in-out infinite;
    z-index: 1;
}

@keyframes rotateCube {
    from { transform: rotate3d(0.8, 0.6, 0.4, 0deg); }
    to   { transform: rotate3d(0.8, 0.6, 0.4, 360deg); }
}

.cubelet {
    position: absolute;
    width: 28px;
    height: 28px;
    left: 50%;
    top: 50%;
    margin-left: -14px;
    margin-top: -14px;
    transform-style: preserve-3d;
    transform: translate3d(var(--tx), var(--ty), var(--tz));
}

.cubelet-face {
    position: absolute;
    width: 28px;
    height: 28px;
    border-radius: 3px;

    &.front  { transform: translateZ(14px);  background: var(--color-cube-front); }
    &.back   { transform: rotateY(180deg) translateZ(14px); background: var(--color-cube-back); }
    &.right  { transform: rotateY(90deg) translateZ(14px);  background: var(--color-cube-right); }
    &.left   { transform: rotateY(-90deg) translateZ(14px); background: var(--color-cube-left); }
    &.top    { transform: rotateX(90deg) translateZ(14px);  background: var(--color-cube-top); }
    &.bottom { transform: rotateX(-90deg) translateZ(14px); background: var(--color-cube-bottom); }

    &.hidden {
        background: var(--color-cube-hidden);
    }
}

/* ========== 卡片 ========== */
.auth-card {
    width: 100%;
    max-width: 400px;
    background: var(--color-card-bg);
    border-radius: 18px;
    box-shadow:
        0 2px 16px var(--color-card-shadow1),
        0 8px 32px var(--color-card-shadow2);
    padding: 40px 36px 36px;
    animation: cardEnter 0.5s ease-out both;
}

@keyframes cardEnter {
    from { opacity: 0; transform: translateY(16px); }
    to   { opacity: 1; transform: translateY(0); }
}

/* ========== Tab 切换 ========== */
.tabs {
    display: flex;
    gap: 32px;
    margin-bottom: 24px;
    border-bottom: 1px solid var(--color-border);
    position: relative;
}

.tab {
    background: none;
    border: none;
    font-size: 16px;
    color: var(--color-text-muted);
    padding: 0 2px 12px;
    cursor: pointer;
    font-family: inherit;
    position: relative;
    z-index: 1;

    &:hover { color: var(--color-text-secondary); }

    &.active {
        color: var(--color-text-primary);
        font-weight: 600;
    }
}

.tab-slider {
    position: absolute;
    bottom: -1px;
    left: 2px;
    width: 32px;
    height: 2.5px;
    background: var(--color-accent);
    border-radius: 2px;
    transition: transform 0.35s cubic-bezier(0.4, 0, 0.2, 1);

    &.right {
        transform: translateX(64px);
    }
}

/* ========== 欢迎文案 ========== */
.welcome {
    font-size: 26px;
    font-weight: 700;
    color: var(--color-text-primary);
    margin: 0 0 4px;
    letter-spacing: -0.3px;
}

.subtitle {
    font-size: 14px;
    color: var(--color-text-muted);
    margin: 0 0 24px;
}

/* ========== 表单容器 + 过渡 ========== */
.form-wrapper {
    overflow: hidden;
}

.form-switch-enter-active,
.form-switch-leave-active {
    transition: opacity 0.2s ease, transform 0.2s ease;
}

.form-switch-enter-from {
    opacity: 0;
    transform: translateX(12px);
}

.form-switch-leave-to {
    opacity: 0;
    transform: translateX(-12px);
}

/* ========== 表单 ========== */
.auth-form {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.input-group {
    position: relative;
    display: flex;
    align-items: center;

    .input-icon {
        position: absolute;
        left: 14px;
        color: var(--color-text-muted);
        z-index: 1;
        pointer-events: none;
    }

    input {
        width: 100%;
        padding: 12px 14px 12px 42px;
        border: 1.5px solid var(--color-border);
        border-radius: 10px;
        font-size: 15px;
        color: var(--color-text-primary);
        background: var(--color-input-bg);
        outline: none;
        font-family: inherit;

        &::placeholder {
            color: var(--color-text-muted);
        }

        &:focus {
            border-color: var(--color-accent);
            background: var(--color-input-focus-bg);
            box-shadow: 0 0 0 3px var(--color-input-focus-ring);
        }
    }

    &:focus-within .input-icon {
        color: var(--color-accent);
    }

    .eye-btn {
        position: absolute;
        right: 10px;
        top: 50%;
        transform: translateY(-50%);
        background: none;
        border: none;
        color: var(--color-text-muted);
        cursor: pointer;
        padding: 6px;
        display: flex;
        align-items: center;

        &:hover { color: var(--color-text-secondary); }
    }
}

/* ========== 辅助选项行 ========== */
.options-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 13px;
    padding: 0 2px;
}

.remember {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;

    input[type="checkbox"] {
        position: absolute;
        opacity: 0;
        width: 0;
        height: 0;
    }

    .check-box {
        flex-shrink: 0;
        width: 18px;
        height: 18px;
        border-radius: 4px;
        border: 1.5px solid var(--color-border);
        background: var(--color-checkbox-bg);
        display: flex;
        align-items: center;
        justify-content: center;
    }

    input:checked + .check-box,
    .check-box.checked {
        background: var(--color-accent);
        border-color: var(--color-accent);
    }

    .remember-text {
        color: var(--color-text-secondary);
    }
}

.link {
    color: var(--color-accent);
    text-decoration: none;
    font-weight: 500;

    &:hover {
        opacity: 0.75;
    }
}

/* ========== 按钮 ========== */
.btn-primary {
    width: 100%;
    padding: 13px;
    background: var(--color-accent);
    color: var(--color-btn-text);
    border: none;
    border-radius: 10px;
    font-size: 15px;
    font-weight: 600;
    cursor: pointer;
    font-family: inherit;

    &:hover {
        background: var(--color-accent-hover);
        transform: translateY(-1px);
        box-shadow: 0 4px 16px var(--color-btn-shadow);
    }

    &:active { transform: translateY(0); }
}

.btn-text {
    width: 100%;
    padding: 10px;
    background: none;
    border: none;
    color: var(--color-text-secondary);
    font-size: 14px;
    cursor: pointer;
    font-family: inherit;

    &:hover { color: var(--color-text-primary); }
}

/* ========== 页脚 ========== */
.footer-slogan {
    text-align: center;
    font-size: 11px;
    color: var(--color-footer);
    margin: 24px 0 0;
    letter-spacing: 0.5px;
}

/* ========== 响应式微调 ========== */
@media (max-width: 440px) {
    .auth-card {
        padding: 32px 24px 28px;
        border-radius: 14px;
    }

    .welcome { font-size: 22px; }

    .tabs { gap: 24px; }

    .tab-slider {
        width: 28px;

        &.right { transform: translateX(52px); }
    }

    .theme-toggle {
        top: 16px;
        right: 16px;
        width: 36px;
        height: 36px;
    }
}
</style>
