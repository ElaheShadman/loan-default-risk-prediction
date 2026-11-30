import { cloneElement, useEffect, useId, useState } from "react"
import { ChevronDown, Info } from "lucide-react"
import { NumberInput } from "@/components/ui/number-input"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Button } from "@/components/ui/button"
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "@/components/ui/select"
import { Tooltip, TooltipTrigger, TooltipContent } from "@/components/ui/tooltip"
import { MathFormula } from "@/components/ui/math-formula"
import { calculateDti } from "@/lib/debt-to-income"
import applicationExamples from "@/lib/application-examples.json"
import { useMobile } from "@/lib/use-mobile"

// ── SAP-style section panel ───────────────────────────────────────────────────
function Section({ title, children, cols = 3 }) {
  return (
    <section className="bg-white border border-border rounded-sm" aria-label={title}>
      <div className="bg-[#f0f4f8] border-b border-border px-5 py-2">
        <h2 className="text-base font-semibold text-primary uppercase tracking-wide">{title}</h2>
      </div>
      <div className={`input-grid input-grid-${cols} grid gap-x-5 gap-y-6 p-4`}>
        {children}
      </div>
    </section>
  )
}

// ── Field wrapper ─────────────────────────────────────────────────────────────
function TipDetail({ label, children }) {
  return (
    <div className="border-t border-primary/15 pt-3">
      <p className="font-semibold text-primary mb-1">{label}</p>
      <div>{children}</div>
    </div>
  )
}

function Field({ label, tip, hint, error, children, span = 1 }) {
  const id = useId()
  return (
    <div className={`flex flex-col gap-2 col-span-${span}`}>
      <div className="field-label flex items-center gap-1.5">
        <Label id={`${id}-label`} htmlFor={id}>{label}</Label>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              aria-label={`About ${label}`}
              className="info-trigger inline-flex shrink-0 items-center justify-center w-4 h-4 rounded-full bg-muted text-muted-foreground hover:bg-primary hover:text-primary-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            >
              <Info className="w-2.5 h-2.5" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="top">
            <p className="font-semibold text-primary mb-3">{label}</p>
            <div className="space-y-3">{tip}</div>
          </TooltipContent>
        </Tooltip>
      </div>
      {cloneElement(children, {
        id,
        "aria-labelledby": `${id}-label`,
        ...(error ? { "aria-invalid": true, "aria-describedby": `${id}-error` } : {}),
      })}
      {error && <p id={`${id}-error`} role="alert" className="text-xs text-destructive leading-tight">{error}</p>}
      {hint && <p className="text-xs text-muted-foreground leading-tight">{hint}</p>}
    </div>
  )
}

// ── SelectField helper ────────────────────────────────────────────────────────
function SelectField({ value, onChange, options, ...props }) {
  const mobile = useMobile()
  if (mobile) {
    return (
      <select {...props} className="mobile-native-select" value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => {
          const val = typeof option === "string" ? option : option.value
          const label = typeof option === "string" ? option : option.label
          return <option key={val} value={val}>{label}</option>
        })}
      </select>
    )
  }
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger {...props}><SelectValue /></SelectTrigger>
      <SelectContent>
        {options.map((o) => {
          const val = typeof o === "string" ? o : o.value
          const lbl = typeof o === "string" ? o : o.label
          return <SelectItem key={val} value={val}>{lbl}</SelectItem>
        })}
      </SelectContent>
    </Select>
  )
}

// ── Main form ─────────────────────────────────────────────────────────────────
export default function LoanForm({ options, onResult }) {
  const d = options.defaults

  const [form, setForm] = useState({
    loan_amnt:            String(Math.round(d.loan_amnt ?? 12000)),
    term:                 d.term ?? "36 months",
    purpose:              d.purpose ?? "debt_consolidation",
    annual_inc:           String(Math.round((d.annual_inc ?? 64000) / 1000) * 1000),
    home_ownership:       d.home_ownership ?? "MORTGAGE",
    fico_avg:             String(Math.round(d.fico_avg ?? 692)),
    mths_since_recent_inq: String(Math.round(d.mths_since_recent_inq ?? 5)),
    mort_acc:             String(Math.round(d.mort_acc ?? 1)),
    acc_open_past_24mths: String(Math.round(d.acc_open_past_24mths ?? 4)),
    total_bc_limit:       String(Math.round(d.total_bc_limit ?? 14600)),
    total_rev_hi_lim:     String(Math.round((d.total_rev_hi_lim ?? 23650) / 100) * 100),
    mo_sin_old_rev_tl_op: String(Math.round(d.mo_sin_old_rev_tl_op ?? 166)),
    tot_hi_cred_lim:      String(Math.round((d.tot_hi_cred_lim ?? 109238) / 1000) * 1000),
  })
  const [monthlyDebtPayments, setMonthlyDebtPayments] = useState(() =>
    ((Math.round((d.annual_inc ?? 64000) / 1000) * 1000 / 12) * Number((d.dti ?? 17.6).toFixed(1)) / 100).toFixed(2)
  )
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [inputVersion, setInputVersion] = useState(0)
  const [exampleNotice, setExampleNotice] = useState(null)
  const dti = calculateDti(monthlyDebtPayments, form.annual_inc)
  const dtiError = dti !== null && dti > 100
    ? "DTI must not exceed 100%. Check monthly debt payments and annual income."
    : null

  const set = (key) => (val) => setForm((f) => ({ ...f, [key]: val }))
  const setNum = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  useEffect(() => {
    if (!exampleNotice) return
    const timeout = window.setTimeout(() => setExampleNotice(null), 5000)
    return () => window.clearTimeout(timeout)
  }, [exampleNotice])

  function loadExample(example) {
    if (loading) return
    setForm({ ...example.form })
    setMonthlyDebtPayments(example.monthlyDebtPayments)
    setError(null)
    setInputVersion((version) => version + 1)
    setExampleNotice({ title: example.title })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (dti === null || dtiError) {
      e.currentTarget.querySelector('[aria-invalid="true"]')?.focus()
      return
    }
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
    setLoading(true)
    setError(null)
    try {
      const res = await fetch("/api/score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, dti: dti.toFixed(1) }),
      })
      if (!res.ok) {
        const response = await res.json().catch(() => null)
        setError(response?.error ?? "The assessment could not be completed. Please try again.")
        return
      }
      onResult(await res.json())
    } catch {
      setError("Could not reach the assessment server. Please try again.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="application-layout" aria-busy={loading} autoComplete="off">
      <div className="input-panel">
        <div key={inputVersion} className="input-scroll" role="region" aria-label="Application inputs" tabIndex={0}>

      {/* ── LOAN DETAILS ── */}
      <Section title="Loan Details" cols={3}>
        <Field label="Loan Amount (USD)"
          tip={<>
            <p>The total amount the applicant is requesting to borrow.</p>
            <TipDetail label="Accepted amount">
              <p><strong>$500–$40,000</strong>, in increments of $500.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.loan_amnt} onChange={setNum("loan_amnt")} min={500} max={40000} step={500} required />
        </Field>

        <Field label="Loan Term"
          tip={<>
            <p>The length of time available to repay the loan.</p>
            <TipDetail label="Compare the terms">
              <ul className="list-disc pl-5 space-y-2">
                <li><strong>36 months:</strong> Higher monthly payments, typically less total interest.</li>
                <li><strong>60 months:</strong> Lower monthly payments, typically more total interest.</li>
              </ul>
            </TipDetail>
          </>}>
          <SelectField value={form.term} onChange={set("term")} options={options.term_options} />
        </Field>

        <Field label="Loan Purpose"
          tip={<>
            <p>The applicant's stated reason for borrowing.</p>
            <TipDetail label="Why it matters">
              <p>Default risk varies by purpose. Small business loans carry significantly higher risk than car or credit card loans.</p>
            </TipDetail>
          </>}>
          <SelectField value={form.purpose} onChange={set("purpose")} options={options.purpose_options} />
        </Field>
      </Section>

      {/* ── APPLICANT PROFILE ── */}
      <Section title="Applicant Profile" cols={3}>
        <Field label="Annual Income (USD)"
          tip={<>
            <p>Total yearly income <strong>before taxes</strong>, from all sources.</p>
            <TipDetail label="How it is used">
              <p>Assesses repayment capacity and calculates the loan-to-income ratio (LTI).</p>
            </TipDetail>
            <TipDetail label="LTI formula">
              <MathFormula math={String.raw`\mathrm{LTI} = \frac{\text{Loan amount}}{\text{Annual income}}`} />
            </TipDetail>
          </>}>
          <NumberInput value={form.annual_inc} onChange={setNum("annual_inc")} min={1000} step={1000} required />
        </Field>

        <Field label="Monthly Debt Payments (USD)"
          tip={<>
            <p>Total required monthly payments on <strong>existing debts</strong>, before this loan.</p>
            <TipDetail label="Include">
              <ul className="list-disc pl-5 space-y-1">
                <li>Car, student, and existing personal loan payments</li>
                <li>Minimum required credit card payments</li>
              </ul>
            </TipDetail>
            <TipDetail label="Leave out">
              <p>The proposed loan payment, groceries, utilities, and everyday expenses.</p>
            </TipDetail>
            <TipDetail label="How it is used">
              <p>Combined with annual income to calculate DTI automatically. Enter <strong>0</strong> if no existing debt payments.</p>
            </TipDetail>
          </>}>
          <NumberInput value={monthlyDebtPayments} onChange={(event) => setMonthlyDebtPayments(event.target.value)} min={0} step={0.01} required />
        </Field>

        <Field label="Home Ownership"
          tip={<>
            <p>The applicant's current housing arrangement.</p>
            <TipDetail label="Choose the matching option">
              <ul className="list-disc pl-5 space-y-2">
                <li><strong>Rent:</strong> Rents their home.</li>
                <li><strong>Own:</strong> Owns their home outright.</li>
                <li><strong>Mortgage:</strong> Owns with a mortgage.</li>
                <li><strong>Other:</strong> Another arrangement.</li>
              </ul>
            </TipDetail>
          </>}>
          <SelectField value={form.home_ownership} onChange={set("home_ownership")} options={options.home_ownership_options} />
        </Field>

        <Field label="Mortgage Accounts"
          tip={<>
            <p>Number of mortgage accounts on the applicant's credit report.</p>
            <TipDetail label="Why it matters">
              <p>More mortgage accounts generally indicate a longer, more established credit history.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.mort_acc} onChange={setNum("mort_acc")} min={0} step={1} />
        </Field>

        <Field label="Accounts Opened Past 24 Months"
          tip={<>
            <p>Number of new credit accounts opened in the past two years.</p>
            <TipDetail label="Why it matters">
              <p>Many recently opened accounts can indicate aggressive credit-seeking behaviour, which is associated with higher default risk.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.acc_open_past_24mths} onChange={setNum("acc_open_past_24mths")} min={0} step={1} />
        </Field>

        <Field label="Months Since Oldest Revolving Account"
          tip={<>
            <p>Age of the applicant's oldest open revolving credit account, in months.</p>
            <TipDetail label="Why it matters">
              <p>A longer revolving credit history indicates greater experience managing credit, which is associated with lower default risk.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.mo_sin_old_rev_tl_op} onChange={setNum("mo_sin_old_rev_tl_op")} min={0} step={1} />
        </Field>
      </Section>

      {/* ── CREDIT PROFILE ── */}
      <Section title="Credit Profile" cols={4}>
        <Field label="FICO Credit Score"
          tip={<>
            <p><strong>Fair Isaac Corporation</strong> score — a standardised measure of the applicant's credit history. Higher scores indicate lower default risk.</p>
            <TipDetail label="Score range">
              <p><strong>300</strong> (poor) to <strong>850</strong> (excellent).</p>
            </TipDetail>
            <TipDetail label="If you have a range">
              <p>Enter the midpoint. For <strong>680–684</strong>:</p>
              <MathFormula math={String.raw`\frac{680 + 684}{2} = 682`} />
            </TipDetail>
          </>}>
          <NumberInput value={form.fico_avg} onChange={setNum("fico_avg")} min={300} max={850} step={1} required />
        </Field>

        <Field label="Debt-to-Income Ratio (DTI) %"
          error={dtiError}
          tip={<>
            <p>Percentage of gross monthly income used for existing debt payments. Calculated automatically.</p>
            <TipDetail label="Formula">
              <MathFormula math={String.raw`\mathrm{DTI} = \frac{\text{Monthly debt payments}}{\text{Gross monthly income}} \times 100`} />
            </TipDetail>
          </>}>
          <Input type="text" value={dti === null ? "" : dti.toFixed(1)} readOnly placeholder="—" className={`bg-muted font-semibold ${dtiError ? "border-destructive text-destructive focus-visible:ring-destructive" : ""}`} />
        </Field>

        <Field label="Months Since Last Inquiry"
          tip={<>
            <p>Months since the most recent hard inquiry on the applicant's credit report.</p>
            <TipDetail label="Why it matters">
              <p>Very recent inquiries can indicate active borrowing. Enter <strong>0</strong> if it happened within the current month.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.mths_since_recent_inq} onChange={setNum("mths_since_recent_inq")} min={0} max={240} step={1} />
        </Field>

        <Field label="Total Bankcard Limit (USD)"
          tip={<>
            <p>Sum of all bank-issued credit card limits on the applicant's credit report.</p>
            <TipDetail label="Why it matters">
              <p>A higher total bankcard limit generally indicates a stronger credit profile and lower default risk.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.total_bc_limit} onChange={setNum("total_bc_limit")} min={0} step={100} />
        </Field>

        <Field label="Total Revolving Credit Limit (USD)"
          tip={<>
            <p>Sum of all revolving credit limits (credit cards, lines of credit) on the applicant's credit report.</p>
            <TipDetail label="Why it matters">
              <p>A higher revolving limit indicates broader access to credit, generally associated with lower default risk.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.total_rev_hi_lim} onChange={setNum("total_rev_hi_lim")} min={0} step={100} />
        </Field>

        <Field label="Total High Credit Limit (USD)"
          tip={<>
            <p>Highest credit limit across all accounts on the applicant's credit report.</p>
            <TipDetail label="Why it matters">
              <p>A higher total credit limit reflects lenders' historical willingness to extend credit, indicating lower perceived risk.</p>
            </TipDetail>
          </>}>
          <NumberInput value={form.tot_hi_cred_lim} onChange={setNum("tot_hi_cred_lim")} min={0} step={1000} />
        </Field>
      </Section>

        </div>
      </div>

      <aside className="assessment-panel" aria-labelledby="assessment-title">
        <div className="assessment-intro">
          <h2 id="assessment-title" className="text-xl font-semibold text-primary">Assessment</h2>
        </div>
        <Button type="submit" size="lg" disabled={loading} className="assessment-submit w-full h-12 px-4 text-base font-bold shrink-0">
          {loading ? "Assessing…" : "Assess Application →"}
        </Button>
        {error && <p role="alert" className="assessment-error text-sm text-destructive">{error}</p>}
        <details className="application-examples group w-full border-t border-border pt-3">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-3 text-base font-semibold uppercase tracking-wide text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
            Examples
            <ChevronDown className="h-4 w-4 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <ul className="mt-3 divide-y divide-border">
            {applicationExamples.map((example) => (
              <li key={example.id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <h3 className="text-base font-semibold text-primary">{example.title}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">Expected: {example.expectedRiskTier}</p>
                </div>
                <Button type="button" size="sm" disabled={loading} onClick={() => loadExample(example)} aria-label={`Set ${example.title} example`} className="shrink-0 px-4 text-base font-semibold">
                  Set
                </Button>
              </li>
            ))}
          </ul>
        </details>
      </aside>

      <div className="mobile-assessment-action">
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <Button type="submit" size="lg" disabled={loading} className="w-full h-12 text-base font-bold">
          {loading ? "Assessing…" : "Assess Application →"}
        </Button>
      </div>

      {exampleNotice && (
        <div key={inputVersion} role="status" className="example-notice fixed top-4 left-4 right-4 sm:left-auto z-50 max-w-[calc(100vw-2rem)] sm:max-w-[26rem] rounded-md border-2 border-primary bg-white px-4 py-3 text-base font-medium text-primary shadow-lg">
          Example loaded and set. Click Assess Application.
        </div>
      )}

    </form>
  )
}
