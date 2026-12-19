// src/pages/NotFoundPage.tsx
import NotFound from '@/components/Lottie/404.tsx'
import { Button } from '@/components/ui/button.tsx'
import { useNavigate } from 'react-router-dom'

const NotFoundPage = () => {
  const navigate = useNavigate()

  return (
    <div className="flex min-h-screen w-full flex-col items-center justify-center text-gray-500">
      <div className="text-center">
        <h1 className="mb-4 text-4xl font-bold">This page doesn't exist</h1>
        <p className="mb-4 text-lg">Check the address, or go back to your notes.</p>
        <Button onClick={() => navigate('/notebooks')} className="hover:underline">
          Back to notes
        </Button>
      </div>
      <div>
        <NotFound />
      </div>
    </div>
  )
}

export default NotFoundPage
