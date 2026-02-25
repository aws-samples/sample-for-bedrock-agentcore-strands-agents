import { useAuth } from '../contexts/AuthContext';

export function PendingApproval() {
  const { user, logout } = useAuth();
  
  const isPending = user?.status === 'pending';
  const isRejected = user?.status === 'rejected';

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-4">
      <div className="max-w-md w-full bg-surface/50 rounded-2xl border border-white/10 p-8 text-center">
        {isPending ? (
          <>
            <div className="w-16 h-16 mx-auto mb-6 rounded-full bg-yellow-500/20 flex items-center justify-center">
              <svg className="w-8 h-8 text-yellow-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <h1 className="text-2xl font-bold text-white mb-3">Account Pending Approval</h1>
            <p className="text-slate-400 mb-6">
              Your account is awaiting administrator approval. You will be able to access the system once approved.
            </p>
          </>
        ) : isRejected ? (
          <>
            <div className="w-16 h-16 mx-auto mb-6 rounded-full bg-red-500/20 flex items-center justify-center">
              <svg className="w-8 h-8 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </div>
            <h1 className="text-2xl font-bold text-white mb-3">Account Rejected</h1>
            <p className="text-slate-400 mb-6">
              Sorry, your account application was not approved. Please contact the administrator if you have questions.
            </p>
          </>
        ) : null}
        
        <div className="space-y-3">
          {user && (
            <div className="p-4 bg-white/5 rounded-lg">
              <div className="flex items-center gap-3">
                {user.picture ? (
                  <img src={user.picture} alt={user.name} className="w-10 h-10 rounded-full" />
                ) : (
                  <div className="w-10 h-10 rounded-full bg-primary/20 flex items-center justify-center text-primary">
                    {user.name.charAt(0).toUpperCase()}
                  </div>
                )}
                <div className="text-left">
                  <div className="text-white font-medium">{user.name}</div>
                  <div className="text-slate-400 text-sm">{user.email}</div>
                </div>
              </div>
            </div>
          )}
          
          <button
            onClick={logout}
            className="w-full py-3 px-4 bg-white/10 hover:bg-white/20 text-white rounded-lg transition-colors cursor-pointer"
          >
            Sign Out
          </button>
        </div>
      </div>
    </div>
  );
}
