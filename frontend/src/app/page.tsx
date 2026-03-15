export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-24">
      <div className="text-center">
        <h1 className="text-4xl font-bold mb-4">
          AI Health Record Management System
        </h1>
        <p className="text-xl text-gray-600 mb-8">
          Secure, AI-powered medical record management
        </p>
        <div className="flex gap-4 justify-center">
          <a
            href="/login"
            className="px-6 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
          >
            Login
          </a>
          <a
            href="/signup"
            className="px-6 py-3 border border-primary-600 text-primary-600 rounded-lg hover:bg-primary-50"
          >
            Sign Up
          </a>
        </div>
      </div>
    </main>
  )
}
