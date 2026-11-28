"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CalendarClock, Loader2, Play } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { generatePlan, getLatestPlan, getPlanOptions, PlanOptions, PlanResponse } from "@/lib/interviewApi";

const schema = z.object({
  company: z.string().min(1, "Pick a company"),
  role: z.string().min(1, "Pick a role"),
  rounds: z.array(z.string()).min(1, "Choose at least one round"),
  persona: z.string().min(1, "Pick an interviewer"),
  interview_date: z.string().optional(),
  bias_trait: z.string().optional(),
});
type FormValues = z.infer<typeof schema>;

const card = "rounded-2xl border border-slate-800 bg-slate-900/60 p-6";
const field = "w-full rounded-lg bg-slate-950 border border-slate-700 p-2.5 text-sm";

export default function PlannerPage() {
  const { user, token } = useAuth();
  const [options, setOptions] = useState<PlanOptions | null>(null);
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Record<string, boolean>>({});

  const { register, handleSubmit, control, watch, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { company: "amazon", role: "SDE-1", rounds: ["Technical", "Coding", "HR"], persona: "friendly", interview_date: "", bias_trait: "" },
  });
  const persona = watch("persona");

  useEffect(() => {
    getPlanOptions().then(setOptions).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!user || !token) return;
    getLatestPlan(token, user.id).then(setPlan).catch(() => undefined);
  }, [user, token]);

  useEffect(() => {
    if (!plan) return;
    try {
      setDone(JSON.parse(window.localStorage.getItem(`prepwise_plan_${plan.id}`) || "{}"));
    } catch {
      setDone({});
    }
  }, [plan]);

  function toggle(key: string) {
    const next = { ...done, [key]: !done[key] };
    setDone(next);
    try {
      window.localStorage.setItem(`prepwise_plan_${plan?.id}`, JSON.stringify(next));
    } catch {
      /* storage unavailable: checklist still works for this visit */
    }
  }

  async function onSubmit(v: FormValues) {
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const res = await generatePlan(token, {
        company: v.company,
        role: v.role,
        rounds: v.rounds,
        persona: v.persona,
        interview_date: v.interview_date || undefined,
        bias_trait: v.persona === "biased" ? v.bias_trait || undefined : undefined,
      });
      setPlan(res);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!user || !token) {
    return (
      <div className={card}>
        <h1 className="text-2xl font-bold">Prep Planner</h1>
        <p className="mt-2 text-sm text-slate-400">Use “Demo Sign In” (top right) to get started.</p>
      </div>
    );
  }

  const today = new Date().toISOString().slice(0, 10);
  const doneCount = plan ? plan.plan.days.reduce((n, d) => n + d.tasks.filter((_, i) => done[`${d.day}-${i}`]).length, 0) : 0;
  const totalTasks = plan ? plan.plan.days.reduce((n, d) => n + d.tasks.length, 0) : 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <CalendarClock className="h-6 w-6 text-indigo-400" /> Prep Planner
        </h1>
        <p className="text-sm text-slate-400">Choose what you are preparing for. We build a day-by-day plan and the interview setup.</p>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit(onSubmit)} className={card + " grid gap-5 md:grid-cols-2"}>
        <label className="space-y-1 text-sm">
          <span className="text-slate-300">Target company</span>
          <select className={field} {...register("company")}>
            {options?.companies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="text-slate-300">Role</span>
          <select className={field} {...register("role")}>
            {options?.roles.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>

        <Controller
          control={control}
          name="rounds"
          render={({ field: f }) => (
            <fieldset className="space-y-1 text-sm">
              <legend className="text-slate-300">Rounds</legend>
              <div className="flex flex-wrap gap-3 pt-1">
                {options?.rounds.map((r) => (
                  <label key={r} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={f.value.includes(r)}
                      onChange={(e) => f.onChange(e.target.checked ? [...f.value, r] : f.value.filter((x) => x !== r))}
                    />
                    {r}
                  </label>
                ))}
              </div>
              {formState.errors.rounds && <p className="text-xs text-red-400">{formState.errors.rounds.message}</p>}
            </fieldset>
          )}
        />

        <label className="space-y-1 text-sm">
          <span className="text-slate-300">Interview date (optional, sizes the plan)</span>
          <input type="date" min={today} className={field} {...register("interview_date")} />
        </label>

        <fieldset className="md:col-span-2 space-y-2 text-sm">
          <legend className="text-slate-300">Interviewer persona</legend>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {options?.personas.map((p) => (
              <label
                key={p.id}
                className={`cursor-pointer rounded-xl border p-3 ${
                  persona === p.id ? "border-indigo-500 bg-indigo-500/10" : "border-slate-800 bg-slate-950/40"
                }`}
              >
                <input type="radio" value={p.id} className="sr-only" {...register("persona")} />
                <div className="font-medium">{p.label}</div>
                <div className="text-xs text-slate-400">{p.blurb}</div>
              </label>
            ))}
          </div>
          {persona === "biased" && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200 space-y-2">
              <p>
                <strong>Simulation only.</strong> This interviewer role-plays an unfair, skeptical interviewer so you can practise staying composed.
                It is not feedback about you.
              </p>
              <label className="flex items-center gap-2">
                Trait to simulate bias about:
                <select className="rounded bg-slate-950 border border-slate-700 p-1" {...register("bias_trait")}>
                  <option value="">General skepticism</option>
                  {options?.bias_traits.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
            </div>
          )}
        </fieldset>

        <div className="md:col-span-2">
          <button
            type="submit"
            disabled={busy || !options}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            {busy ? "AI is building your plan…" : "Generate plan"}
          </button>
        </div>
      </form>

      {plan && (
        <>
          <div className={card + " space-y-3"}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold">Interview setup</h2>
                <p className="text-sm text-slate-400">
                  {plan.company} · {plan.role} · {plan.persona} interviewer · {plan.session_config.question_budget} questions · starts{" "}
                  {plan.session_config.starting_difficulty}
                </p>
              </div>
              <Link
                href="/interview"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-emerald-600 hover:bg-emerald-500 text-white"
              >
                <Play className="h-4 w-4" /> Start mock interview
              </Link>
            </div>
            <dl className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-sm">
              {[
                ["Rounds", plan.rounds.join(" → ")],
                ["Culture", plan.culture],
                ["Plan length", `${plan.plan.num_days} days`],
                ["Plan by", plan.plan.generated_by],
              ].map(([k, v]) => (
                <div key={k} className="rounded-lg bg-slate-950/50 px-3 py-2">
                  <dt className="text-xs text-slate-500">{k}</dt>
                  <dd className="font-medium">{v}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className={card + " space-y-4"}>
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Your plan</h2>
              <span className="text-xs text-slate-400">
                {doneCount}/{totalTasks} tasks done
              </span>
            </div>
            {plan.plan.summary && <p className="text-sm text-slate-300">{plan.plan.summary}</p>}
            <ol className="space-y-3">
              {plan.plan.days.map((d) => (
                <li key={d.day} className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
                  <div className="text-sm font-medium">
                    Day {d.day}: <span className="text-indigo-300">{d.focus}</span>
                  </div>
                  <ul className="mt-2 space-y-1">
                    {d.tasks.map((t, i) => (
                      <li key={i}>
                        <label className="flex items-start gap-2 text-sm text-slate-300">
                          <input type="checkbox" className="mt-1" checked={!!done[`${d.day}-${i}`]} onChange={() => toggle(`${d.day}-${i}`)} />
                          <span className={done[`${d.day}-${i}`] ? "line-through text-slate-500" : ""}>{t}</span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          </div>
        </>
      )}
    </div>
  );
}
