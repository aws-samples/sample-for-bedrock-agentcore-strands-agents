import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Navigate } from 'react-router-dom';
import api from '../services/api';
import type { UserListItem, UserStatus } from '../types';

type TabType = 'pending' | 'all';

interface UsersResponse {
  success: boolean;
  data: {
    users: UserListItem[];
    total: number;
    skip: number;
    limit: number;
  };
}

interface PendingUsersResponse {
  success: boolean;
  data: UserListItem[];
}

interface UpdateUserResponse {
  success: boolean;
  data: UserListItem;
}

interface DeleteUserResponse {
  success: boolean;
  message: string;
}

export function Admin() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<TabType>('pending');
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [pendingUsers, setPendingUsers] = useState<UserListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  // Check if user is super admin
  const isSuperAdmin = user?.role === 'super_admin';

  const fetchPendingUsers = useCallback(async () => {
    try {
      const response = await api.get<PendingUsersResponse>('/admin/users/pending');
      if (response.success) {
        setPendingUsers(response.data);
      }
    } catch (err) {
      console.error('Failed to fetch pending users:', err);
    }
  }, []);

  const fetchAllUsers = useCallback(async () => {
    try {
      const response = await api.get<UsersResponse>('/admin/users');
      if (response.success) {
        setUsers(response.data.users);
      }
    } catch (err) {
      console.error('Failed to fetch users:', err);
    }
  }, []);

  useEffect(() => {
    if (!isSuperAdmin) return;

    const fetchData = async () => {
      setLoading(true);
      setError(null);
      try {
        await Promise.all([fetchPendingUsers(), fetchAllUsers()]);
      } catch {
        setError('Failed to load user data');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [isSuperAdmin, fetchPendingUsers, fetchAllUsers]);

  const handleStatusUpdate = async (userId: string, status: UserStatus) => {
    setActionLoading(userId);
    try {
      const response = await api.patch<UpdateUserResponse>(`/admin/users/${userId}/status`, { status });
      if (response.success) {
        await Promise.all([fetchPendingUsers(), fetchAllUsers()]);
      }
    } catch (err) {
      console.error('Failed to update user status:', err);
      setError('Failed to update user status');
    } finally {
      setActionLoading(null);
    }
  };

  const handleDeleteUser = async (userId: string) => {
    if (!confirm('Are you sure you want to delete this user? This action cannot be undone.')) return;

    setActionLoading(userId);
    try {
      const response = await api.delete<DeleteUserResponse>(`/admin/users/${userId}`);
      if (response.success) {
        await Promise.all([fetchPendingUsers(), fetchAllUsers()]);
      }
    } catch (err) {
      console.error('Failed to delete user:', err);
      setError('Failed to delete user');
    } finally {
      setActionLoading(null);
    }
  };

  // Redirect non-super-admin users
  if (!isSuperAdmin) {
    return <Navigate to="/" replace />;
  }

  const getStatusBadge = (status: UserStatus) => {
    const styles = {
      pending: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
      approved: 'bg-green-500/20 text-green-400 border-green-500/30',
      rejected: 'bg-red-500/20 text-red-400 border-red-500/30',
    };
    const labels = {
      pending: 'Pending',
      approved: 'Approved',
      rejected: 'Rejected',
    };
    return (
      <span className={`px-2 py-1 text-xs rounded-full border ${styles[status]}`}>
        {labels[status]}
      </span>
    );
  };

  const getRoleBadge = (role: string) => {
    const styles: Record<string, string> = {
      super_admin: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
      admin: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
      user: 'bg-slate-500/20 text-slate-400 border-slate-500/30',
    };
    const labels: Record<string, string> = {
      super_admin: 'Super Admin',
      admin: 'Admin',
      user: 'User',
    };
    return (
      <span className={`px-2 py-1 text-xs rounded-full border ${styles[role] || styles.user}`}>
        {labels[role] || role}
      </span>
    );
  };

  const formatDate = (dateStr: string | null) => {
    if (!dateStr) return '-';
    return new Date(dateStr).toLocaleString();
  };

  const renderUserRow = (u: UserListItem) => (
    <tr key={u.id} className="border-b border-white/5 hover:bg-white/5 transition-colors">
      <td className="px-4 py-3">
        <div className="flex items-center gap-3">
          {u.picture ? (
            <img src={u.picture} alt={u.name} className="w-8 h-8 rounded-full" />
          ) : (
            <div className="w-8 h-8 rounded-full bg-primary/20 flex items-center justify-center text-primary text-sm">
              {u.name.charAt(0).toUpperCase()}
            </div>
          )}
          <div>
            <div className="text-white font-medium">{u.name}</div>
            <div className="text-slate-400 text-sm">{u.email}</div>
          </div>
        </div>
      </td>
      <td className="px-4 py-3">{getRoleBadge(u.role)}</td>
      <td className="px-4 py-3">{getStatusBadge(u.status)}</td>
      <td className="px-4 py-3 text-slate-400 text-sm">{formatDate(u.created_at)}</td>
      <td className="px-4 py-3 text-slate-400 text-sm">{formatDate(u.last_login)}</td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          {u.status === 'pending' && (
            <>
              <button
                onClick={() => handleStatusUpdate(u.id, 'approved')}
                disabled={actionLoading === u.id}
                className="px-3 py-1 text-xs bg-green-500/20 text-green-400 rounded hover:bg-green-500/30 transition-colors disabled:opacity-50 cursor-pointer"
              >
                Approve
              </button>
              <button
                onClick={() => handleStatusUpdate(u.id, 'rejected')}
                disabled={actionLoading === u.id}
                className="px-3 py-1 text-xs bg-red-500/20 text-red-400 rounded hover:bg-red-500/30 transition-colors disabled:opacity-50 cursor-pointer"
              >
                Reject
              </button>
            </>
          )}
          {u.status === 'rejected' && (
            <button
              onClick={() => handleStatusUpdate(u.id, 'approved')}
              disabled={actionLoading === u.id}
              className="px-3 py-1 text-xs bg-green-500/20 text-green-400 rounded hover:bg-green-500/30 transition-colors disabled:opacity-50 cursor-pointer"
            >
              Approve
            </button>
          )}
          {u.status === 'approved' && u.role !== 'super_admin' && (
            <button
              onClick={() => handleStatusUpdate(u.id, 'rejected')}
              disabled={actionLoading === u.id}
              className="px-3 py-1 text-xs bg-yellow-500/20 text-yellow-400 rounded hover:bg-yellow-500/30 transition-colors disabled:opacity-50 cursor-pointer"
            >
              Disable
            </button>
          )}
          {u.role !== 'super_admin' && (
            <button
              onClick={() => handleDeleteUser(u.id)}
              disabled={actionLoading === u.id}
              className="px-3 py-1 text-xs bg-red-500/20 text-red-400 rounded hover:bg-red-500/30 transition-colors disabled:opacity-50 cursor-pointer"
            >
              Delete
            </button>
          )}
        </div>
      </td>
    </tr>
  );

  return (
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8">
          <h1 className="text-2xl font-bold text-white mb-2">User Management</h1>
          <p className="text-slate-400">Manage system users and approve new registrations</p>
        </div>

        {error && (
          <div className="mb-4 p-4 bg-red-500/20 border border-red-500/30 rounded-lg text-red-400">
            {error}
          </div>
        )}

        {/* Tabs */}
        <div className="flex gap-4 mb-6 border-b border-white/10">
          <button
            onClick={() => setActiveTab('pending')}
            className={`pb-3 px-1 text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'pending'
                ? 'text-primary border-b-2 border-primary'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Pending ({pendingUsers.length})
          </button>
          <button
            onClick={() => setActiveTab('all')}
            className={`pb-3 px-1 text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'all'
                ? 'text-primary border-b-2 border-primary'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            All Users ({users.length})
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-12">
            <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          </div>
        ) : (
          <div className="bg-surface/50 rounded-xl border border-white/10 overflow-hidden">
            <table className="w-full">
              <thead>
                <tr className="border-b border-white/10 bg-white/5">
                  <th className="px-4 py-3 text-left text-sm font-medium text-slate-400">User</th>
                  <th className="px-4 py-3 text-left text-sm font-medium text-slate-400">Role</th>
                  <th className="px-4 py-3 text-left text-sm font-medium text-slate-400">Status</th>
                  <th className="px-4 py-3 text-left text-sm font-medium text-slate-400">Created</th>
                  <th className="px-4 py-3 text-left text-sm font-medium text-slate-400">Last Login</th>
                  <th className="px-4 py-3 text-left text-sm font-medium text-slate-400">Actions</th>
                </tr>
              </thead>
              <tbody>
                {activeTab === 'pending' ? (
                  pendingUsers.length > 0 ? (
                    pendingUsers.map((u) => renderUserRow(u))
                  ) : (
                    <tr>
                      <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                        No pending users
                      </td>
                    </tr>
                  )
                ) : users.length > 0 ? (
                  users.map((u) => renderUserRow(u))
                ) : (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                      No users found
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
