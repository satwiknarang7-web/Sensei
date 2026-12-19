import request from '@/utils/request'
import toast from 'react-hot-toast'

export const generateNote = async (data: {
  video_url: string
  platform: string
  quality: string
  model_name: string
  provider_id: string
  task_id?: string
  format: Array<string>
  style: string
  extras?: string
  video_understand?: boolean
  video_interval?: number
  grid_size: Array<number>
}) => {
  try {
    console.log('generateNote', data)
    const response = await request.post('/generate_note', data)

    if (!response) {
      if (response.data.msg) {
        toast.error(response.data.msg)
      }
      return null
    }
    toast.success('Note generation started!')

    console.log('res', response)
    // 成功提示

    return response
  } catch (e: any) {
    console.error('Request failed', e)

    // 错误提示
    // toast.error('Note generation failed. Please try again.')

    throw e // 抛出错误以便调用方处理
  }
}

export const delete_task = async ({ video_id, platform }) => {
  try {
    const data = {
      video_id,
      platform,
    }
    const res = await request.post('/delete_task', data)


      toast.success('Notes deleted')
      return res
  } catch (e) {
    toast.error('Could not delete the notes')
    console.error('Could not delete the task:', e)
    throw e
  }
}

export const get_task_status = async (task_id: string) => {
  try {
    // 成功提示

    return await request.get('/task_status/' + task_id)
  } catch (e) {
    console.error('Request failed', e)

    // 错误提示
    toast.error('Note generation failed. Please try again.')

    throw e // 抛出错误以便调用方处理
  }
}
