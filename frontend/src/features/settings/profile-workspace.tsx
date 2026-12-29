"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { AlertCircle, ArrowRight, Camera, Check, UserRound } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { getProfile, patchProfile, uploadProfileAvatar, deleteProfileAvatar } from "@/services/workspace-ext";
import type { UserProfile } from "@/types/api";

function formatAccountCreated(profile: UserProfile): string {
  const value = new Date(profile.account_created_at);
  const parts = new Intl.DateTimeFormat(profile.language_code, {
    year: "numeric", month: "2-digit", day: "2-digit", timeZone: profile.timezone,
  }).formatToParts(value);
  const dateParts = Object.fromEntries(parts.filter((part) => part.type !== "literal").map((part) => [part.type, part.value]));
  const formattedDate = profile.date_format === "locale"
    ? new Intl.DateTimeFormat(profile.language_code, { dateStyle: "medium", timeZone: profile.timezone }).format(value)
    : (profile.date_format === "ymd"
      ? `${dateParts.year}-${dateParts.month}-${dateParts.day}`
      : profile.date_format === "dmy"
        ? `${dateParts.day}/${dateParts.month}/${dateParts.year}`
        : `${dateParts.month}/${dateParts.day}/${dateParts.year}`);
  const formattedTime = new Intl.DateTimeFormat(profile.language_code, {
    hour: "numeric", minute: "2-digit", hour12: profile.time_format === "12h", timeZone: profile.timezone,
  }).format(value);
  return `${formattedDate} · ${formattedTime}`;
}

export function ProfileWorkspace() {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [username, setUsername] = useState("");
  const [bio, setBio] = useState("");
  const [language, setLanguage] = useState("en");
  const [timezone, setTimezone] = useState("UTC");
  const [country, setCountry] = useState("");
  const [dateFormat, setDateFormat] = useState<UserProfile["date_format"]>("locale");
  const [timeFormat, setTimeFormat] = useState<UserProfile["time_format"]>("24h");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [avatarPending, setAvatarPending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getProfile().then((value) => {
      if (cancelled) return;
      setProfile(value);
      setDisplayName(value.display_name ?? "");
      setUsername(value.username ?? "");
      setBio(value.bio ?? "");
      setLanguage(value.language_code);
      setTimezone(value.timezone);
      setCountry(value.country_code ?? "");
      setDateFormat(value.date_format);
      setTimeFormat(value.time_format);
    }).catch((err) => {
      if (!cancelled) setError(err instanceof Error ? err.message : "Could not load your profile.");
    }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await patchProfile({
        display_name: displayName.trim() || null,
        username: username.trim() || null,
        bio: bio.trim() || null,
        language_code: language.trim(),
        timezone: timezone.trim(),
        country_code: country.trim() || null,
        date_format: dateFormat,
        time_format: timeFormat,
      });
      setProfile(updated);
      setNotice("Profile saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your profile.");
    } finally {
      setSaving(false);
    }
  }

  async function updateAvatar(file?: File) {
    if (!file || avatarPending) return;
    if (file.size > 2 * 1024 * 1024) {
      setError("Choose an image that is 2 MB or smaller.");
      return;
    }
    setAvatarPending(true);
    setError(null);
    setNotice(null);
    try {
      setProfile(await uploadProfileAvatar(file));
      setNotice("Profile image updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update your profile image.");
    } finally {
      setAvatarPending(false);
    }
  }

  async function removeAvatar() {
    if (avatarPending) return;
    setAvatarPending(true);
    setError(null);
    try {
      await deleteProfileAvatar();
      setProfile((current) => current ? { ...current, avatar_url: null, avatar_updated_at: null } : current);
      setNotice("Profile image removed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove your profile image.");
    } finally {
      setAvatarPending(false);
    }
  }

  const timezoneOptions = Array.from(new Set(["UTC", timezone, ...(typeof Intl !== "undefined" && "supportedValuesOf" in Intl
    ? (Intl as typeof Intl & { supportedValuesOf: (key: "timeZone") => string[] }).supportedValuesOf("timeZone")
    : ["America/Los_Angeles", "America/New_York", "Europe/London", "Europe/Paris", "Asia/Kolkata", "Asia/Tokyo", "Australia/Sydney"])])).sort();

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader title="Profile" description="Your personal details, regional preferences, and account identity." actions={<Link href="/settings" className="inline-flex items-center gap-2 text-[13px] font-medium text-primary hover:underline">Settings <ArrowRight className="h-4 w-4" /></Link>} />
      {notice ? <div role="status" className="rounded-sm border border-success-tint/30 bg-success-tint/10 px-3 py-2 text-[13px] text-success-tint">{notice}</div> : null}
      {error ? <div role="alert" className="flex items-start gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /><span>{error}</span></div> : null}
      {loading ? <p role="status" className="text-[13px] text-on-surface-variant">Loading profile…</p> : null}
      {!loading && profile ? <>
        <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(250px,0.8fr)]">
          <Card>
            <CardHeader><CardTitle>Personal information</CardTitle><CardDescription>These details belong to your account and are private to you.</CardDescription></CardHeader>
            <CardContent>
              <form onSubmit={(event) => void save(event)} className="space-y-4">
                <div className="flex flex-wrap items-center gap-4 pb-2">
                  <div role="img" aria-label={profile.avatar_url ? "Your profile image" : "No profile image"} className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-full border border-outline-variant bg-surface-container text-on-surface-variant" style={profile.avatar_url ? { backgroundImage: `url("${profile.avatar_url}?v=${encodeURIComponent(profile.avatar_updated_at ?? "")}")`, backgroundPosition: "center", backgroundSize: "cover" } : undefined}>{profile.avatar_url ? null : <UserRound className="h-7 w-7" aria-hidden="true" />}</div>
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface hover:bg-surface-high focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-primary">
                      <Camera className="h-3.5 w-3.5" /> {avatarPending ? "Uploading…" : "Upload image"}
                      <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" disabled={avatarPending} onChange={(event) => { void updateAvatar(event.target.files?.[0]); event.currentTarget.value = ""; }} />
                    </label>
                    {profile.avatar_url ? <Button size="sm" disabled={avatarPending} onClick={() => void removeAvatar()}>Remove image</Button> : null}
                    <p className="basis-full text-[12px] text-on-surface-variant">PNG, JPEG, or WebP · up to 2 MB. Stored with your account in PostgreSQL.</p>
                  </div>
                </div>
                <Input label="Display name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={80} autoComplete="name" />
                <Input label="Username" value={username} onChange={(event) => setUsername(event.target.value)} maxLength={32} minLength={3} pattern="[A-Za-z0-9_]{3,32}" hint="3–32 letters, numbers, or underscores. Usernames are unique." autoComplete="username" />
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-on-surface">About you<textarea value={bio} onChange={(event) => setBio(event.target.value)} maxLength={500} rows={4} className="w-full resize-y rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] font-normal text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary" placeholder="A short introduction (optional)" /><span className="text-right text-[11px] font-normal text-on-surface-variant">{bio.length}/500</span></label>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Input label="Language code" value={language} onChange={(event) => setLanguage(event.target.value)} maxLength={16} hint="For example, en or en-GB." />
                  <label className="flex flex-col gap-1.5"><span className="text-[12px] font-medium text-on-surface">Time zone</span><select value={timezone} onChange={(event) => setTimezone(event.target.value)} className="h-9 min-w-0 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">{timezoneOptions.map((zone) => <option key={zone} value={zone}>{zone.replaceAll("_", " ")}</option>)}</select></label>
                </div>
                <div className="grid gap-4 sm:grid-cols-3">
                  <Input label="Country/region code" value={country} onChange={(event) => setCountry(event.target.value.toUpperCase())} maxLength={2} pattern="[A-Za-z]{2}" placeholder="US" hint="Two-letter code, optional." />
                  <label className="flex flex-col gap-1.5"><span className="text-[12px] font-medium text-on-surface">Date format</span><select value={dateFormat} onChange={(event) => setDateFormat(event.target.value as UserProfile["date_format"])} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] focus-visible:outline-2 focus-visible:outline-primary"><option value="locale">Language default</option><option value="mdy">Month / day / year</option><option value="dmy">Day / month / year</option><option value="ymd">Year / month / day</option></select></label>
                  <label className="flex flex-col gap-1.5"><span className="text-[12px] font-medium text-on-surface">Time format</span><select value={timeFormat} onChange={(event) => setTimeFormat(event.target.value as UserProfile["time_format"])} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] focus-visible:outline-2 focus-visible:outline-primary"><option value="12h">12-hour</option><option value="24h">24-hour</option></select></label>
                </div>
                <Button type="submit" variant="primary" disabled={saving}>{saving ? "Saving…" : <><Check className="h-3.5 w-3.5" /> Save profile</>}</Button>
              </form>
            </CardContent>
          </Card>
          <div className="space-y-5">
            <Card><CardHeader><CardTitle>Account overview</CardTitle><CardDescription>Identity and account information held by Synapse.</CardDescription></CardHeader><CardContent className="space-y-3 text-[13px]">
              <div><p className="text-[11px] text-on-surface-variant">Email address</p><p className="break-all font-medium">{profile.email}</p></div>
              <div><p className="text-[11px] text-on-surface-variant">Account created</p><p>{formatAccountCreated(profile)}</p></div>
              <div><p className="text-[11px] text-on-surface-variant">Account status</p><Badge variant="success" dot>Active</Badge></div>
              <div><p className="text-[11px] text-on-surface-variant">Google identity</p><p>{profile.google_connected ? "Connected" : "Not connected"}</p></div>
              <p className="border-t border-outline-variant pt-3 text-[12px] leading-5 text-on-surface-variant">Subscription and storage usage are not shown because this deployment does not expose a billing plan or measured storage service.</p>
            </CardContent></Card>
            <Card><CardHeader><CardTitle>Security and data</CardTitle><CardDescription>Manage signed-in devices and download your workspace data.</CardDescription></CardHeader><CardContent><Link href="/settings#privacy-security" className="inline-flex items-center gap-2 text-[13px] font-medium text-primary hover:underline">Open privacy and security settings <ArrowRight className="h-4 w-4" /></Link></CardContent></Card>
          </div>
        </div>
      </> : null}
    </div>
  );
}
