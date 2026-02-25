import { useState, useEffect, useCallback } from 'react';
import api from '../services/api';
import type { SATask, WeeklySummary } from '../types';

const priorityStyles: Record<string, string> = {
  low: 'bg-slate-100 text-slate-600',
  medium: 'bg-blue-100 text-blue-700',
  high: 'bg-amber-100 text-amber-700',
  urgent: 'bg-red-100 text-red-700',
};

const statusStyles: Record<string, string> = {
  pending: 'bg-slate-100 text-slate-600',
  in_progress: 'bg-blue-100 text-blue-700',
  completed: 'bg-emerald-100 text-emerald-700',
  cancelled: 'bg-slate-100 text-slate-400',
};

function Tasks() {
  const [tasks, setTasks] = useState<SATask[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState('');
  const [clientFilter, setClientFilter] = useState('');
  const [viewMode, setViewMode] = useState<'list' | 'weekly'>('list');
  const [weeklySummary, setWeeklySummary] = useState<WeeklySummary | null>(null);

  // Create task form
  const [showForm, setShowForm] = useState(false);
  const [newTask, setNewTask] = useState({ description: '', client: '', due_date: '', priority: 'medium' });

  const fetchTasks = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await api.getTasks({
        status: statusFilter || undefined,
        client: clientFilter || undefined,
      });
      setTasks(response.tasks || []);
    } catch { setError('Failed to load tasks.'); }
    finally { setIsLoading(false); }
  }, [statusFilter, clientFilter]);

  const fetchWeekly = useCallback(async () => {
    try {
      const data = await api.getWeeklySummary();
      setWeeklySummary(data);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { fetchTasks(); }, [fetchTasks]);
  useEffect(() => { if (viewMode === 'weekly') fetchWeekly(); }, [viewMode, fetchWeekly]);

  const handleCreate = async () => {
    if (!newTask.description.trim()) return;
    try {
      const task = await api.createTask({
        description: newTask.description,
        client: newTask.client || undefined,
        due_date: newTask.due_date || undefined,
        priority: newTask.priority,
      });
      setTasks(prev => [task, ...prev]);
      setNewTask({ description: '', client: '', due_date: '', priority: 'medium' });
      setShowForm(false);
    } catch { setError('Failed to create task.'); }
  };

  const handleComplete = async (id: string) => {
    try {
      const updated = await api.completeTask(id);
      setTasks(prev => prev.map(t => t.id === id ? updated : t));
    } catch { setError('Failed to complete task.'); }
  };

  const handleUncomplete = async (id: string) => {
    try {
      const updated = await api.uncompleteTask(id);
      setTasks(prev => prev.map(t => t.id === id ? updated : t));
    } catch { setError('Failed to revert task.'); }
  };

  const toggleComplete = (task: SATask) => {
    if (task.status === 'completed') {
      handleUncomplete(task.id);
    } else {
      handleComplete(task.id);
    }
  };

  const [deleteConfirm, setDeleteConfirm] = useState<string | null>(null);

  const handleDelete = async (id: string) => {
    try {
      await api.deleteTask(id);
      setTasks(prev => prev.filter(t => t.id !== id));
      setDeleteConfirm(null);
    } catch { setError('Failed to delete task.'); }
  };

  const allClients = [...new Set(tasks.map(t => t.client).filter(Boolean) as string[])].sort();

  const formatDate = (d: string) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  const formatDateTime = (d: string) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });

  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <div className="relative">
          <div className="w-12 h-12 rounded-full border-4 border-slate-200" />
          <div className="absolute top-0 left-0 w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin" />
        </div>
        <p className="mt-4 text-slate-500 font-medium">Loading tasks...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white">
      <div className="px-4 sm:px-6 lg:px-8 py-8">
        <div className="max-w-4xl mx-auto">
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
            <div>
              <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-1">Tasks</h1>
              <p className="text-slate-500 text-sm">{tasks.length} tasks</p>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={() => setViewMode(viewMode === 'list' ? 'weekly' : 'list')} className="px-3 py-2 text-sm text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 cursor-pointer">
                {viewMode === 'list' ? 'Weekly View' : 'List View'}
              </button>
              <button onClick={() => setShowForm(!showForm)} className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 cursor-pointer">
                + New Task
              </button>
            </div>
          </div>

          {/* Create form */}
          {showForm && (
            <div className="bg-white rounded-2xl border border-slate-200 p-5 mb-6">
              <h3 className="font-semibold text-slate-900 mb-3">New Task</h3>
              <div className="space-y-3">
                <input type="text" placeholder="Task description..." value={newTask.description} onChange={e => setNewTask({ ...newTask, description: e.target.value })} className="w-full px-4 py-2.5 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                <div className="flex gap-3">
                  <input type="text" placeholder="Client (optional)" value={newTask.client} onChange={e => setNewTask({ ...newTask, client: e.target.value })} className="flex-1 px-4 py-2.5 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                  <input type="date" value={newTask.due_date} onChange={e => setNewTask({ ...newTask, due_date: e.target.value })} className="px-4 py-2.5 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                  <select value={newTask.priority} onChange={e => setNewTask({ ...newTask, priority: e.target.value })} className="px-3 py-2.5 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500">
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="urgent">Urgent</option>
                  </select>
                </div>
                <div className="flex gap-2">
                  <button onClick={handleCreate} className="px-4 py-2 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 cursor-pointer">Create</button>
                  <button onClick={() => setShowForm(false)} className="px-4 py-2 text-slate-600 hover:bg-slate-100 rounded-xl text-sm cursor-pointer">Cancel</button>
                </div>
              </div>
            </div>
          )}

          {/* Filters */}
          <div className="flex gap-3 mb-6">
            <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} className="px-3 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500">
              <option value="">All Status</option>
              <option value="pending">Pending</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
            {allClients.length > 0 && (
              <select value={clientFilter} onChange={e => setClientFilter(e.target.value)} className="px-3 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500">
                <option value="">All Clients</option>
                {allClients.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            )}
          </div>

          {error && (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 flex items-center justify-between">
              <span>{error}</span>
              <button onClick={fetchTasks} className="text-red-600 hover:text-red-700 font-medium underline cursor-pointer">Retry</button>
            </div>
          )}

          {viewMode === 'list' ? (
            tasks.length === 0 ? (
              <div className="text-center py-16 bg-white rounded-2xl border border-slate-200">
                <div className="w-20 h-20 mx-auto mb-6 bg-slate-100 rounded-2xl flex items-center justify-center text-slate-400">
                  <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
                </div>
                <h3 className="text-lg font-semibold text-slate-900 mb-2">No tasks yet</h3>
                <p className="text-slate-600">Create tasks via chat or click "New Task" above.</p>
              </div>
            ) : (
              <div className="bg-white rounded-2xl border border-slate-200 divide-y divide-slate-100">
                {tasks.map(task => (
                  <div key={task.id} className={`flex items-center gap-4 px-5 py-4 hover:bg-slate-50 transition-colors ${task.is_overdue ? 'border-l-4 border-l-red-400' : ''}`}>
                    {/* Checkbox */}
                    <button
                      onClick={() => toggleComplete(task)}
                      className={`w-5 h-5 rounded-full border-2 flex items-center justify-center flex-shrink-0 cursor-pointer ${
                        task.status === 'completed' ? 'bg-emerald-500 border-emerald-500 text-white hover:bg-emerald-400' : 'border-slate-300 hover:border-indigo-500'
                      }`}
                    >
                      {task.status === 'completed' && (
                        <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" /></svg>
                      )}
                    </button>

                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className={`font-medium ${task.status === 'completed' ? 'text-slate-400 line-through' : 'text-slate-900'}`}>
                          {task.description}
                        </span>
                        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${priorityStyles[task.priority]}`}>{task.priority}</span>
                        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${statusStyles[task.status]}`}>{task.status}</span>
                      </div>
                      <div className="flex items-center gap-3 text-sm text-slate-500">
                        {task.client && <span>{task.client}</span>}
                        {task.due_date && (
                          <span className={task.is_overdue ? 'text-red-600 font-medium' : ''}>
                            Due: {formatDate(task.due_date)}
                            {task.is_overdue && ' (overdue)'}
                          </span>
                        )}
                        <span>{formatDateTime(task.created_at)}</span>
                      </div>
                    </div>

                    <button
                      onClick={() => setDeleteConfirm(task.id)}
                      className="p-1.5 text-slate-300 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors flex-shrink-0 cursor-pointer"
                      title="Delete task"
                    >
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>
                    </button>
                  </div>
                ))}
              </div>
            )
          ) : (
            /* Weekly summary view */
            weeklySummary ? (
              <div className="space-y-6">
                <div className="flex items-center gap-4 text-sm text-slate-500">
                  <span>Week: {formatDateTime(weeklySummary.week_start)} — {formatDateTime(weeklySummary.week_end)}</span>
                  <span className="text-emerald-600">{weeklySummary.total_completed} completed</span>
                  <span className="text-amber-600">{weeklySummary.total_pending} pending</span>
                </div>
                {Object.entries(weeklySummary.by_client).map(([client, clientTasks]) => (
                  <div key={client} className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
                    <div className="px-5 py-3 bg-slate-50 border-b border-slate-200">
                      <h3 className="font-semibold text-slate-900">{client || 'No Client'}</h3>
                      <span className="text-sm text-slate-500">{clientTasks.length} tasks</span>
                    </div>
                    <div className="divide-y divide-slate-100">
                      {clientTasks.map(task => (
                        <div key={task.id} className="flex items-center gap-3 px-5 py-3">
                          <span className={`w-2 h-2 rounded-full flex-shrink-0 ${task.status === 'completed' ? 'bg-emerald-500' : task.is_overdue ? 'bg-red-500' : 'bg-amber-500'}`} />
                          <span className={`flex-1 text-sm ${task.status === 'completed' ? 'text-slate-400 line-through' : 'text-slate-700'}`}>{task.description}</span>
                          {task.due_date && <span className="text-xs text-slate-400">{formatDate(task.due_date)}</span>}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-8 text-slate-500">Loading weekly summary...</div>
            )
          )}
        </div>
      </div>

      {/* Delete confirmation modal */}
      {deleteConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
          <div className="bg-white rounded-2xl shadow-xl p-6 max-w-sm w-full mx-4">
            <div className="w-12 h-12 mx-auto mb-4 bg-red-100 rounded-full flex items-center justify-center">
              <svg className="w-6 h-6 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>
            </div>
            <h3 className="text-lg font-semibold text-slate-900 text-center mb-2">Delete Task</h3>
            <p className="text-sm text-slate-500 text-center mb-6">This action cannot be undone.</p>
            <div className="flex gap-3">
              <button onClick={() => setDeleteConfirm(null)} className="flex-1 px-4 py-2.5 text-sm font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl transition-colors cursor-pointer">Cancel</button>
              <button onClick={() => handleDelete(deleteConfirm)} className="flex-1 px-4 py-2.5 text-sm font-medium text-white bg-red-600 hover:bg-red-700 rounded-xl transition-colors cursor-pointer">Delete</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default Tasks;
