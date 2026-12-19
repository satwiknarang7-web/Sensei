import axios, { AxiosInstance, AxiosResponse } from 'axios';
import toast from 'react-hot-toast'

// 统一响应类型
export interface IResponse<T = any> {
  code: number;
  msg: string;
  data: T;
}

// 允许调用方在 axios 配置里带 suppressToast: true，让拦截器对【预期内的失败】
// 不弹全局红 toast（例如 onboarding 撞名重试、轮询健康检查）。业务代码自己 catch 处理。
declare module 'axios' {
  export interface AxiosRequestConfig {
    suppressToast?: boolean
  }
}

// 模拟一个消息提示函数 (实际项目中会使用UI库的组件，如 Ant Design 的 message 或 Element UI 的 ElMessage)
// This function simulates a message display (in real projects, you'd use a UI library's component)

const baseURL = import.meta.env.VITE_API_BASE_URL;

// 创建实例
 const request: AxiosInstance = axios.create({
  baseURL: baseURL || '/api',
  timeout: 30000, // the free backend can be slow to wake up
  withCredentials: true,
});

// Sessions live in an HttpOnly cookie that page scripts can't read (so a script injected into
// the page can't steal it). localStorage only keeps a "probably signed in" hint, so the app
// knows whether to ask /auth/me on load. Every request carries X-Sensei: 1, which other
// websites can't add, so they can't make changes on a student's behalf.
const SIGNED_IN_HINT = 'sensei-signed-in'
const OLD_TOKEN_KEY = 'sensei-session'
export const SIGNED_OUT_EVENT = 'sensei:signed-out'
export const NEED_KEY_EVENT = 'sensei:need-gemini-key'
localStorage.removeItem(OLD_TOKEN_KEY) // v1 kept the token itself here
export const getSession = () => localStorage.getItem(SIGNED_IN_HINT) === '1'
export const setSession = () => localStorage.setItem(SIGNED_IN_HINT, '1')
export const clearSession = () => localStorage.removeItem(SIGNED_IN_HINT)

request.interceptors.request.use(config => {
  config.headers.set('X-Sensei', '1')
  return config
})

// 响应拦截器
request.interceptors.response.use(
  (response: AxiosResponse<IResponse>) => {
    const res = response.data;
    if (res.code === 0) {
      // 业务成功，可以根据需要显示成功消息，或者不显示（如果操作本身就是可见的）
      // showMessage('success', res.msg || '操作成功'); // 如果需要显示成功消息
      return res.data; // 返回data部分，简化后续业务代码
    } else {
      // SENSEI: the user has no Gemini key yet; the app sends them to set one up.
      if (res.code === 300201) {
        window.dispatchEvent(new Event(NEED_KEY_EVENT))
        return Promise.reject(res)
      }
      // 业务错误，统一显示后端返回的错误消息（除非调用方显式 suppressToast）
      if (!response.config?.suppressToast) {
        toast.error(res.msg || 'Something went wrong. Please try again.');
      }
      return Promise.reject(res); // 拒绝Promise，让业务代码可以捕获并处理
    }
  },
  async (error) => {
    // SENSEI: the session expired or was revoked: sign out and show the login page.
    if (error?.response?.status === 401) {
      if (getSession()) {
        clearSession()
        window.dispatchEvent(new Event(SIGNED_OUT_EVENT))
      }
      return Promise.reject(error?.response?.data || { code: 401, msg: 'Please log in', data: null })
    }
    const suppress = error?.config?.suppressToast === true
    // 网络/服务器错误
    const res = error?.response?.data as IResponse | undefined;
    if (res?.data?.need_key) {
      window.dispatchEvent(new Event(NEED_KEY_EVENT))
      return Promise.reject(res)
    }
    if (res) {
      // 如果后端有返回错误信息，则显示后端信息
      if (!suppress) toast.error(res.msg || 'Server error. Please try again.');
      return Promise.reject(res);
    } else {
      // 没有响应数据（如网络中断），显示通用网络错误
      if (!suppress) toast.error('Request failed. Check your connection or try again.')
      return Promise.reject({
        code: -1,
        msg: 'Request failed. Check your connection.',
        data: null
      } as IResponse);
    }
  }
);

export default request
