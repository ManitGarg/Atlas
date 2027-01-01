import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Pencil, PiggyBank, Plus, Trash2, TrendingDown, TrendingUp, Wallet } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Badge,
  ConfirmModal,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Modal,
  PageHeader,
  StatCard,
  SuccessBanner,
  formatDate,
  formatMoney,
} from "../components/Ui";
import { apiFetch, ApiError } from "../lib/api";
import type {
  Budget,
  CategoryType,
  FinanceCategory,
  FinanceSummary,
  Transaction,
  TransactionType,
} from "../types/api";

const PIE_COLORS = ["#4f46e5", "#059669", "#d97706", "#e11d48", "#0284c7", "#7c3aed"];

interface PendingDelete {
  url: string;
  label: string;
  successMsg: string;
}

export function FinancePage() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [categories, setCategories] = useState<FinanceCategory[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [summary, setSummary] = useState<FinanceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<PendingDelete | null>(null);

  // Create forms
  const [txType, setTxType] = useState<TransactionType>("expense");
  const [txAmount, setTxAmount] = useState("");
  const [txDate, setTxDate] = useState(() => now.toISOString().slice(0, 10));
  const [txCatId, setTxCatId] = useState("");
  const [txDesc, setTxDesc] = useState("");

  const [catName, setCatName] = useState("");
  const [catType, setCatType] = useState<CategoryType>("expense");

  const [budCatId, setBudCatId] = useState("");
  const [budLimit, setBudLimit] = useState("");

  // Edit Transaction modal
  const [editingTx, setEditingTx] = useState<Transaction | null>(null);
  const [eTxType, setETxType] = useState<TransactionType>("expense");
  const [eTxAmount, setETxAmount] = useState("");
  const [eTxDate, setETxDate] = useState("");
  const [eTxCatId, setETxCatId] = useState("");
  const [eTxDesc, setETxDesc] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [c, tx, b, s] = await Promise.all([
        apiFetch<FinanceCategory[]>("/api/v1/finance/categories"),
        apiFetch<Transaction[]>("/api/v1/finance/transactions"),
        apiFetch<Budget[]>(`/api/v1/finance/budgets?year=${year}&month=${month}`),
        apiFetch<FinanceSummary>(`/api/v1/finance/summary?year=${year}&month=${month}`),
      ]);
      setCategories(c);
      setTransactions(tx);
      setBudgets(b);
      setSummary(s);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load finance data.");
    } finally {
      setLoading(false);
    }
  }, [year, month]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const catNameById = (id: number | null, fallback = "Uncategorized") =>
    id === null ? fallback : categories.find((c) => c.id === id)?.name || "Uncategorized";

  const addTransaction = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/finance/transactions", {
        method: "POST",
        body: JSON.stringify({
          transaction_type: txType,
          amount: txAmount,
          transaction_date: txDate,
          category_id: txCatId ? Number(txCatId) : null,
          description: txDesc.trim() || null,
        }),
      });
      setTxAmount("");
      setTxDesc("");
      setNotice("Transaction recorded.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record transaction.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditTx = (tx: Transaction) => {
    setEditingTx(tx);
    setETxType(tx.transaction_type);
    setETxAmount(tx.amount);
    setETxDate(tx.transaction_date);
    setETxCatId(tx.category_id ? String(tx.category_id) : "");
    setETxDesc(tx.description || "");
  };

  const saveEditTx = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingTx || submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch(`/api/v1/finance/transactions/${editingTx.id}`, {
        method: "PUT",
        body: JSON.stringify({
          transaction_type: eTxType,
          amount: eTxAmount,
          transaction_date: eTxDate,
          category_id: eTxCatId ? Number(eTxCatId) : null,
          description: eTxDesc.trim() || null,
        }),
      });
      setEditingTx(null);
      setNotice("Transaction updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update transaction.");
    } finally {
      setSubmitting(false);
    }
  };

  const addCategory = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/finance/categories", {
        method: "POST",
        body: JSON.stringify({ name: catName.trim(), category_type: catType }),
      });
      setCatName("");
      setNotice("Category added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add category.");
    } finally {
      setSubmitting(false);
    }
  };

  const addBudget = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/finance/budgets", {
        method: "POST",
        body: JSON.stringify({
          year,
          month,
          category_id: budCatId ? Number(budCatId) : null,
          amount_limit: budLimit,
        }),
      });
      setBudLimit("");
      setNotice("Budget saved.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save budget.");
    } finally {
      setSubmitting(false);
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete || submitting) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(pendingDelete.url, { method: "DELETE" });
      setNotice(pendingDelete.successMsg);
      setPendingDelete(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
      setPendingDelete(null);
    } finally {
      setSubmitting(false);
    }
  };

  const barData = summary
    ? [
        { name: "Income", amount: Number(summary.monthly_income) },
        { name: "Pocket Money", amount: Number(summary.monthly_pocket_money) },
        { name: "Expenses", amount: Number(summary.monthly_expenses) },
      ]
    : [];

  const pieData = summary
    ? summary.category_breakdown.map((item) => ({
        name: item.category_name,
        value: Number(item.total_amount),
      }))
    : [];

  return (
    <div>
      <PageHeader
        title="Finance"
        subtitle="Track pocket money, income, expenses, budgets, and monthly summaries."
        action={
          <div className="row">
            <select className="select" style={{ width: 110 }} value={month} onChange={(e) => setMonth(Number(e.target.value))}>
              {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
                <option key={m} value={m}>Month {m}</option>
              ))}
            </select>
            <input
              className="input"
              style={{ width: 95 }}
              type="number"
              min="2000"
              max="2100"
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
            />
          </div>
        }
      />
      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      {loading ? (
        <LoadingState />
      ) : (
        <div className="stack" style={{ gap: 20 }}>
          {summary && (
            <div className="grid grid-4">
              <StatCard label="Available Balance" value={`₹${formatMoney(summary.available_balance)}`} icon={<Wallet size={20} />} tone="primary" />
              <StatCard label="Monthly Income" value={`₹${formatMoney(summary.monthly_income)}`} icon={<TrendingUp size={20} />} tone="success" />
              <StatCard label="Pocket Money" value={`₹${formatMoney(summary.monthly_pocket_money)}`} icon={<PiggyBank size={20} />} tone="info" />
              <StatCard
                label="Monthly Expenses"
                value={`₹${formatMoney(summary.monthly_expenses)}`}
                hint={
                  summary.budget_utilisation_percentage !== null
                    ? `${summary.budget_utilisation_percentage}% of budget`
                    : "No overall budget"
                }
                icon={<TrendingDown size={20} />}
                tone="danger"
              />
            </div>
          )}

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">Monthly Inflow vs Expenses</h2>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={barData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e7f0" />
                    <XAxis dataKey="name" fontSize={12} />
                    <YAxis fontSize={12} />
                    <Tooltip />
                    <Bar dataKey="amount" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h2 className="card-title">Expense Breakdown by Category</h2>
              {pieData.length === 0 ? (
                <EmptyState message="No expenses recorded for this month." />
              ) : (
                <div style={{ width: "100%", height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={pieData} dataKey="value" nameKey="name" outerRadius={80} label>
                        {pieData.map((entry, idx) => (
                          <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-3" style={{ alignItems: "start" }}>
            <form className="card stack" onSubmit={addTransaction}>
              <h2 className="card-title">Record Transaction</h2>
              <select className="select" value={txType} onChange={(e) => setTxType(e.target.value as TransactionType)}>
                <option value="expense">Expense</option>
                <option value="pocket_money">Pocket money</option>
                <option value="income">Income</option>
              </select>
              <input className="input" type="number" step="0.01" min="0.01" required placeholder="Amount" value={txAmount} onChange={(e) => setTxAmount(e.target.value)} />
              <input className="input" type="date" required value={txDate} onChange={(e) => setTxDate(e.target.value)} />
              <select className="select" value={txCatId} onChange={(e) => setTxCatId(e.target.value)}>
                <option value="">Uncategorized</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.category_type})
                  </option>
                ))}
              </select>
              <input className="input" placeholder="Description" value={txDesc} onChange={(e) => setTxDesc(e.target.value)} />
              <button className="btn btn-primary" type="submit" disabled={submitting}>
                <Plus size={15} /> Add Transaction
              </button>
            </form>

            <form className="card stack" onSubmit={addCategory}>
              <h2 className="card-title">Categories</h2>
              <input className="input" required placeholder="Category name" value={catName} onChange={(e) => setCatName(e.target.value)} />
              <select className="select" value={catType} onChange={(e) => setCatType(e.target.value as CategoryType)}>
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
              <button className="btn btn-secondary" type="submit" disabled={submitting}>
                <Plus size={15} /> Add Category
              </button>
              <div className="stack" style={{ gap: 8, marginTop: 8 }}>
                {categories.map((c) => (
                  <div key={c.id} className="row-between" style={{ fontSize: 13 }}>
                    <span>
                      <strong>{c.name}</strong>{" "}
                      <Badge tone={c.category_type === "income" ? "success" : "warning"}>{c.category_type}</Badge>
                    </span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() =>
                        setPendingDelete({
                          url: `/api/v1/finance/categories/${c.id}`,
                          label: `Delete category "${c.name}"?`,
                          successMsg: "Category deleted.",
                        })
                      }
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            </form>

            <form className="card stack" onSubmit={addBudget}>
              <h2 className="card-title">Monthly Budgets ({month}/{year})</h2>
              <select className="select" value={budCatId} onChange={(e) => setBudCatId(e.target.value)}>
                <option value="">Overall monthly budget</option>
                {categories
                  .filter((c) => c.category_type === "expense")
                  .map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
              </select>
              <input className="input" type="number" step="0.01" min="0.01" required placeholder="Limit amount" value={budLimit} onChange={(e) => setBudLimit(e.target.value)} />
              <button className="btn btn-secondary" type="submit" disabled={submitting}>
                <Plus size={15} /> Set Budget
              </button>
              <div className="stack" style={{ gap: 8, marginTop: 8 }}>
                {budgets.map((b) => (
                  <div key={b.id} className="row-between" style={{ fontSize: 13 }}>
                    <span>
                      <strong>{catNameById(b.category_id, "Overall")}:</strong> ₹{formatMoney(b.amount_limit)}
                    </span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() =>
                        setPendingDelete({
                          url: `/api/v1/finance/budgets/${b.id}`,
                          label: `Delete budget for "${catNameById(b.category_id, "Overall")}"?`,
                          successMsg: "Budget deleted.",
                        })
                      }
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            </form>
          </div>

          <div className="card">
            <h2 className="card-title">Recent Transactions</h2>
            {transactions.length === 0 ? (
              <EmptyState message="No transactions recorded yet." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Type</th>
                      <th>Category</th>
                      <th>Description</th>
                      <th>Amount</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {transactions.map((tx) => (
                      <tr key={tx.id}>
                        <td>{formatDate(tx.transaction_date)}</td>
                        <td>
                          <Badge tone={tx.transaction_type === "expense" ? "danger" : "success"}>
                            {tx.transaction_type.replace("_", " ")}
                          </Badge>
                        </td>
                        <td>{catNameById(tx.category_id)}</td>
                        <td style={{ color: "var(--text-muted)" }}>{tx.description || "—"}</td>
                        <td style={{ fontWeight: 600 }}>
                          {tx.transaction_type === "expense" ? "-" : "+"}₹{formatMoney(tx.amount)}
                        </td>
                        <td>
                          <div className="row">
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEditTx(tx)}>
                              <Pencil size={13} /> Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                setPendingDelete({
                                  url: `/api/v1/finance/transactions/${tx.id}`,
                                  label: `Delete ${tx.transaction_type.replace("_", " ")} of ₹${formatMoney(tx.amount)}?`,
                                  successMsg: "Transaction deleted.",
                                })
                              }
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {editingTx && (
        <Modal title="Edit Transaction" onClose={() => setEditingTx(null)}>
          <form className="stack" onSubmit={saveEditTx}>
            <div className="field">
              <label className="label">Type</label>
              <select className="select" value={eTxType} onChange={(e) => setETxType(e.target.value as TransactionType)}>
                <option value="expense">Expense</option>
                <option value="pocket_money">Pocket money</option>
                <option value="income">Income</option>
              </select>
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Amount</label>
                <input className="input" type="number" step="0.01" min="0.01" required value={eTxAmount} onChange={(e) => setETxAmount(e.target.value)} />
              </div>
              <div className="field">
                <label className="label">Date</label>
                <input className="input" type="date" required value={eTxDate} onChange={(e) => setETxDate(e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label className="label">Category</label>
              <select className="select" value={eTxCatId} onChange={(e) => setETxCatId(e.target.value)}>
                <option value="">Uncategorized</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.category_type})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label className="label">Description</label>
              <input className="input" value={eTxDesc} onChange={(e) => setETxDesc(e.target.value)} />
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditingTx(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {pendingDelete && (
        <ConfirmModal
          title="Confirm deletion"
          message={pendingDelete.label}
          confirmLabel="Delete"
          busy={submitting}
          onConfirm={confirmDelete}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  );
}
