import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  ArrowRight,
  BookOpen,
  BrainCircuit,
  Check,
  Compass,
  Cpu,
  Flame,
  LayoutDashboard,
  Menu,
  Search,
  Users,
  X,
  BarChart3,
  Sparkles,
  Moon,
  Sun,
  Camera,
  Plus,
  Save,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import HabitTracker from "./HabitTracker.jsx";
import AgentStudio from "./AgentStudio.jsx";
import GoalRoadmaps from "./GoalRoadmaps.jsx";
import CommunityHub from "./CommunityHub.jsx";
import ProgressAnalytics from "./ProgressAnalytics.jsx";
import { apiFetch, readApiJson } from "../api.js";

const nav = [
  ["Dashboard", LayoutDashboard],
  ["My Learning", BookOpen],
  ["Roadmaps", Compass],
  ["Communities", Users],
  ["AI Agents", BrainCircuit],
  ["Habit Tracker", Activity],
  ["Progress Analytics", BarChart3],
];

function LearningCard({ compact = false }) {
  return (
    <section className="dash-card learning-card">
      <div className="card-title-row">
        <div>
          <div className="dash-eyebrow">YOUR LEARNING</div>
          <h2>
            {compact ? "Keep your momentum." : "A little progress adds up."}
          </h2>
          <p>Build skills in small, practical steps.</p>
        </div>
        <BookOpen size={19} />
      </div>
      <div className="goal-list">
        {[
          ["Full-stack foundations", 68],
          ["Python & data science", 42],
          ["Portfolio project", 18],
        ]
          .slice(0, compact ? 2 : 3)
          .map(([name, pct]) => (
            <div className="goal-row" key={name}>
              <div className="goal-icon g">
                <BookOpen size={16} />
              </div>
              <div className="goal-detail">
                <b>{name}</b>
                <small>Personal learning path</small>
                <div className="goal-progress">
                  <span style={{ width: `${pct}%` }} />
                </div>
              </div>
              <strong>{pct}%</strong>
            </div>
          ))}
      </div>
      <button
        className="card-link"
        onClick={() =>
          window.dispatchEvent(
            new CustomEvent("cc-nav", { detail: "My Learning" }),
          )
        }
      >
        View learning space <ArrowRight size={15} />
      </button>
    </section>
  );
}

function AgentsCard({ status }) {
  const aiReady = Boolean(status?.cloudflare?.available || status?.ollama?.online);
  const agents = [
    ["Cloud AI", "Public serverless inference", status?.cloudflare?.available],
    ["Local Ollama", "Private GPU assistant", status?.ollama?.online],
    ["Research & MCP", "Live web & YouTube grounding", aiReady],
    [
      "Career Guide",
      "Study and career steps",
      status?.sksi?.available || aiReady,
    ],
  ];
  return (
    <section className="dash-card agent-overview">
      <div className="card-title-row">
        <div>
          <div className="dash-eyebrow">YOUR AI TEAM</div>
          <h2>More than one way to think.</h2>
          <p>A thoughtful assistant for every kind of next step.</p>
        </div>
        <BrainCircuit size={19} />
      </div>
      <div className="overview-agents">
        {agents.map(([name, detail, ready]) => (
          <button
            className="overview-agent"
            key={name}
            onClick={() =>
              window.dispatchEvent(
                new CustomEvent("cc-nav", { detail: "AI Agents" }),
              )
            }
          >
            <i className="oa-icon g">
              <Cpu size={17} />
            </i>
            <span className="provider-label">
              <b>{name}</b>
              <small>{detail}</small>
            </span>
            <span className="oa-state">{ready ? "Ready" : "Soon"}</span>
          </button>
        ))}
      </div>
      <button
        className="card-link"
        onClick={() =>
          window.dispatchEvent(
            new CustomEvent("cc-nav", { detail: "AI Agents" }),
          )
        }
      >
        Open agent workspace <ArrowRight size={15} />
      </button>
    </section>
  );
}

export default function Workspace() {
  const [active, setActive] = useState("Dashboard");
  const [theme, setTheme] = useState(() =>
    document.documentElement.dataset.theme === "dark" ? "dark" : "light",
  );
  const [mobile, setMobile] = useState(false);
  const [status, setStatus] = useState(null);
  const [summary, setSummary] = useState(null);
  const [profile, setProfile] = useState(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [profileEditing, setProfileEditing] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileDraft, setProfileDraft] = useState({ display_name: "", goals: [], skills: [], profile_image: null });
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const searchInputRef = useRef(null);
  const greeting = useMemo(
    () =>
      new Date().getHours() < 12
        ? "Good morning"
        : new Date().getHours() < 18
          ? "Good afternoon"
          : "Good evening",
    [],
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#111813" : "#f2f5f2");
    try {
      localStorage.setItem("cc-theme", theme);
    } catch {}
  }, [theme]);
  useEffect(() => {
    const handler = (e) => setActive(e.detail);
    window.addEventListener("cc-nav", handler);
    return () => window.removeEventListener("cc-nav", handler);
  }, []);
  useEffect(() => {
    let live = true;
    apiFetch("/api/agents/status")
      .then((r) => readApiJson(r))
      .then((s) => {
        if (live) setStatus(s);
      })
      .catch(() => null);
    apiFetch("/api/analytics/progress?user_id=demo-student")
      .then((r) => readApiJson(r))
      .then((a) => {
        if (live) setSummary(a?.summary || a);
      })
      .catch(() => null);
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    const onKeyDown = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchInputRef.current?.focus();
        setSearchOpen(true);
      } else if (event.key === "Escape") {
        setSearchOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);
  const quickJumpItems = useMemo(() => {
    const items = [
      ...nav.map(([label, Icon]) => ({ id: label, label, hint: "Open workspace section", Icon, action: () => setActive(label) })),
      { id: "profile", label: "Personal profile & QR", hint: "View or edit goals & skills", Icon: Users, action: () => openProfile() },
      { id: "theme", label: theme === "dark" ? "Switch to day mode" : "Switch to night mode", hint: "Change workspace appearance", Icon: theme === "dark" ? Sun : Moon, action: () => setTheme((c) => (c === "dark" ? "light" : "dark")) },
    ];
    const q = searchQuery.trim().toLowerCase();
    return q ? items.filter((item) => item.label.toLowerCase().includes(q) || item.hint.toLowerCase().includes(q)) : items;
  }, [searchQuery, theme]);
  const openProfile = async () => {
    setProfileOpen(true);
    if (profile) return;
    setProfileLoading(true);
    setProfileError("");
    try {
      const response = await apiFetch("/api/profile/demo-student");
      const data = await readApiJson(response, "Unable to load profile");
      setProfile(data.profile || data);
    } catch (error) {
      setProfileError(error.message || "Unable to load profile");
    } finally {
      setProfileLoading(false);
    }
  };
  const beginProfileEdit = () => {
    setProfileDraft({
      display_name: profile?.display_name || "",
      goals: profile?.goals?.length ? [...profile.goals] : [""],
      skills: profile?.skills?.length ? [...profile.skills] : [""],
      profile_image: profile?.profile_image || null,
    });
    setProfileEditing(true);
  };
  const updateProfileList = (field, index, value) => setProfileDraft((draft) => ({ ...draft, [field]: draft[field].map((item, itemIndex) => itemIndex === index ? value : item) }));
  const addProfileListItem = (field) => setProfileDraft((draft) => ({ ...draft, [field]: [...draft[field], ""] }));
  const saveProfile = async () => {
    setProfileSaving(true);
    setProfileError("");
    try {
      const response = await apiFetch("/api/profile/demo-student", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...profileDraft, goals: profileDraft.goals.filter(Boolean), skills: profileDraft.skills.filter(Boolean) }) });
      const data = await readApiJson(response, "Unable to save profile");
      setProfile(data.profile || data);
      setProfileEditing(false);
    } catch (error) {
      setProfileError(error.message || "Unable to save profile");
    } finally {
      setProfileSaving(false);
    }
  };
  const readProfileImage = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > 3_500_000) { setProfileError("Please choose an image smaller than 3.5 MB."); return; }
    const reader = new FileReader();
    reader.onload = () => setProfileDraft((draft) => ({ ...draft, profile_image: reader.result }));
    reader.readAsDataURL(file);
  };
  const isPage = (label, eyebrow, title, subtitle, body) => (
    <>
      <div className="ws-page-title">
        <div>
          <div className="dash-eyebrow">{eyebrow}</div>
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </div>
      </div>
      {body}
    </>
  );
  let page;
  if (active === "AI Agents")
    page = isPage(
      "AI Agents",
      "YOUR PERSONAL AI WORKSPACE",
      "Meet your AI team.",
      "A helpful guide for ideas, learning, and your next move.",
      <AgentStudio />,
    );
  else if (active === "Habit Tracker")
    page = isPage(
      active,
      "CONSISTENCY OVER INTENSITY",
      "Make space for small wins.",
      "Track the daily practices that move your goals forward.",
      <HabitTracker />,
    );
  else if (active === "Roadmaps")
    page = isPage(
      active,
      "A DIRECTION, NOT A DEADLINE",
      "Your roadmap can change.",
      "Create multiple goals and generate a practical sequence of milestones.",
      <GoalRoadmaps />,
    );
  else if (active === "Communities")
    page = isPage(
      active,
      "LEARN BETTER TOGETHER",
      "Find your people.",
      "Join public communities or request access to private study groups.",
      <CommunityHub />,
    );
  else if (active === "Progress Analytics")
    page = isPage(
      active,
      "YOUR PROGRESS, IN CONTEXT",
      "See how far you have come.",
      "Goals, habits, streaks, community, and learning over time.",
      <ProgressAnalytics />,
    );
  else if (active === "My Learning")
    page = isPage(
      active,
      "CURIOUS LOOKS GOOD ON YOU",
      `${greeting}, Sam. Keep going.`,
      "Pick up a course, follow your curiosity, and make it yours.",
      <div className="learning-page-grid">
        <LearningCard />
        <div className="dash-card learning-tip">
          <div className="dash-eyebrow">A SMALL SUGGESTION</div>
          <h2>Learn by making.</h2>
          <p>
            Pick one tiny project that uses something you are learning.
            Finishing teaches more than endlessly planning.
          </p>
          <button
            className="primary-green"
            onClick={() => setActive("Roadmaps")}
          >
            Explore your goals <ArrowRight size={15} />
          </button>
        </div>
      </div>,
    );
  else
    page = (
      <>
        <div className="dash-welcome">
          <div>
            <div className="dash-eyebrow">
              <span className="tiny-live" /> YOUR PERSONAL CAREER & LEARNING
              SPACE
            </div>
            <h1>
              {greeting}, Sam.
              <br />
              <span>Your next chapter starts here.</span>
            </h1>
            <p>Make a plan. Build a habit. Explore what is possible with AI.</p>
          </div>
          <div className="welcome-art">
            <div className="welcome-ring ring-one" />
            <div className="welcome-ring ring-two" />
            <span>
              <Compass size={45} />
            </span>
            <i className="art-node node-one" />
            <i className="art-node node-two" />
            <i className="art-node node-three" />
            <div className="welcome-chip">
              <Sparkles size={14} /> A little progress is progress.
            </div>
          </div>
        </div>
        <div className="dashboard-stats">
          <div className="stat-card primary-stat">
            <div className="stat-top">
              <span>ACTIVE GOALS</span>
              <span className="stat-icon">
                <Compass size={17} />
              </span>
            </div>
            <strong>{summary?.goals_total ?? "—"}</strong>
            <div className="stat-caption">
              {summary?.goal_completion_percent ?? 0}% overall completion
            </div>
            <div className="stat-mini-bar">
              <span
                style={{ width: `${summary?.goal_completion_percent || 0}%` }}
              />
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-top">
              <span>HABIT CONSISTENCY</span>
              <span className="stat-icon stat-green">
                <Check size={17} />
              </span>
            </div>
            <strong>
              {summary?.habit_consistency_percent ?? 0}
              <small>%</small>
            </strong>
            <div className="stat-caption">small wins, adding up</div>
            <div className="stat-mini-bar green-bar">
              <span
                style={{ width: `${summary?.habit_consistency_percent || 0}%` }}
              />
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-top">
              <span>AI ASSISTANT</span>
              <span className="stat-icon stat-blue">
                <Cpu size={17} />
              </span>
            </div>
            <strong>{status?.cloudflare?.available || status?.ollama?.online ? "Ready" : "..."}</strong>
            <div className="stat-caption">
              {status?.cloudflare?.available && status?.ollama?.online
                ? "Cloud AI & Local Ollama ready"
                : status?.cloudflare?.available
                  ? "Cloud AI is ready to help"
                  : status?.ollama?.online
                    ? "Local Ollama is ready to help"
                    : "Your assistant is taking a break"}
            </div>
            <div className="stat-service service-neutral">
              <Activity size={12} />
              {status?.cloudflare?.available || status?.ollama?.online ? " READY TO HELP" : " CHECK BACK SOON"}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-top">
              <span>ACTIVE STREAK</span>
              <span className="stat-icon stat-orange">
                <Flame size={17} />
              </span>
            </div>
            <strong>
              {summary?.active_streak_days ?? summary?.active_streak ?? 0}
              <small> days</small>
            </strong>
            <div className="stat-caption">
              A consistent pace beats a sprint.
            </div>
          </div>
        </div>
        <div className="dashboard-columns">
          <div className="dashboard-left">
            <HabitTracker />
            <LearningCard compact />
            <div className="dash-card quick-feature">
              <div className="dash-eyebrow">YOUR CAREER PATHS</div>
              <h2>Turn your goals into a plan.</h2>
              <p>
                Generate chronological roadmaps for each of your active goals.
              </p>
              <button
                className="card-link"
                onClick={() => setActive("Roadmaps")}
              >
                Build a roadmap <ArrowRight size={15} />
              </button>
            </div>
          </div>
          <div className="dashboard-right">
            <AgentsCard status={status} />
            <div className="quick-learning">
              <div className="quick-learn-icon">
                <Users size={18} />
              </div>
              <div>
                <div className="dash-eyebrow">STUDY TOGETHER</div>
                <b>Communities</b>
                <span>Find a group for your goals</span>
              </div>
              <button onClick={() => setActive("Communities")}>
                <ArrowRight size={17} />
              </button>
            </div>
            <div className="quick-learning">
              <div className="quick-learn-icon">
                <BarChart3 size={18} />
              </div>
              <div>
                <div className="dash-eyebrow">YOUR MOMENTUM</div>
                <b>Progress analytics</b>
                <span>See your consistency over time</span>
              </div>
              <button onClick={() => setActive("Progress Analytics")}>
                <ArrowRight size={17} />
              </button>
            </div>
          </div>
        </div>
      </>
    );
  return (
    <div className="workspace-shell">
      <aside className={`workspace-sidebar ${mobile ? "mobile-open" : ""}`}>
        <div className="ws-brand">
          <span className="ws-brand-mark">
            <Compass size={19} />
          </span>
          <span>
            carrier<span>compass</span>
          </span>
          <button className="ws-close" onClick={() => setMobile(false)}>
            <X size={18} />
          </button>
        </div>
        <div className="ws-nav-label">WORKSPACE</div>
        <nav>
          {nav.map(([label, Icon]) => (
            <button
              key={label}
              className={`ws-nav-item ${active === label ? "active" : ""}`}
              onClick={() => {
                setActive(label);
                setMobile(false);
              }}
            >
              <Icon size={17} />
              {label}
              {label === "AI Agents" && <span className="nav-ai-count">4</span>}
            </button>
          ))}
        </nav>
        <div className="ws-sidebar-bottom">
          <div className="local-note">
            <div className="local-note-icon">
              <Cpu size={17} />
            </div>
            <div className="local-note-copy">
              <b>Your AI companion.</b>
              <span>Here to help you move forward.</span>
            </div>
            <i className={status?.cloudflare?.available || status?.ollama?.online ? "green-dot" : "gray-dot"} />
            <small>{status?.cloudflare?.available || status?.ollama?.online ? "READY" : "AWAY"}</small>
          </div>
          <button className="device-mini" onClick={openProfile} aria-label="Open personal profile">
            <div className="device-mini-avatar">S</div>
            <span>
              <b>Student workspace</b>
              <small>Personal learning workspace</small>
            </span>
            <ArrowRight size={13} />
          </button>
        </div>
      </aside>
      <main className="workspace-main">
        <header className="ws-topbar">
          <button className="ws-menu" onClick={() => setMobile(true)}>
            <Menu size={20} />
          </button>
          <div className="ws-breadcrumb">
            Workspace <span>/</span> <b>{active}</b>
          </div>
          <div className="ws-top-actions">
            <div className="ws-search-wrap">
              <label className="ws-search">
                <Search size={16} />
                <input
                  ref={searchInputRef}
                  value={searchQuery}
                  onFocus={() => setSearchOpen(true)}
                  onBlur={() => window.setTimeout(() => setSearchOpen(false), 150)}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setSearchOpen(true);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && quickJumpItems[0]) {
                      e.preventDefault();
                      quickJumpItems[0].action();
                      setSearchQuery("");
                      setSearchOpen(false);
                    }
                  }}
                  placeholder="Search your workspace"
                  aria-label="Search your workspace"
                />
                <kbd>⌘ K</kbd>
              </label>
              {searchOpen && (
                <div className="ws-search-dropdown" role="listbox">
                  {quickJumpItems.length ? (
                    quickJumpItems.map(({ id, label, hint, Icon, action }) => (
                      <button
                        key={id}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault();
                          action();
                          setSearchQuery("");
                          setSearchOpen(false);
                        }}
                      >
                        <Icon size={14} />
                        <span>
                          <b>{label}</b>
                          <small>{hint}</small>
                        </span>
                        <ArrowRight size={12} />
                      </button>
                    ))
                  ) : (
                    <div className="ws-search-empty">No matching sections</div>
                  )}
                </div>
              )}
            </div>
            <button
              className="theme-toggle"
              type="button"
              onClick={() =>
                setTheme((current) => (current === "dark" ? "light" : "dark"))
              }
              aria-label={
                theme === "dark" ? "Switch to day mode" : "Switch to night mode"
              }
              aria-pressed={theme === "dark"}
              title={
                theme === "dark" ? "Switch to day mode" : "Switch to night mode"
              }
            >
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            </button>
            <button className="ws-avatar" onClick={openProfile} aria-label="Open personal profile" title="Open personal profile">S</button>
          </div>
        </header>
        <div className="ws-content">
          {page}
          <footer className="ws-footer">
            <span>A thoughtful career is built one small step at a time.</span>
            <span>
              CARRIERCOMPASS <i>✳</i>
            </span>
          </footer>
        </div>
      </main>
      {profileOpen && (
        <div
          className="workspace-profile-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setProfileOpen(false);
          }}
        >
          <section className="workspace-profile-modal" role="dialog" aria-modal="true" aria-label="Personal profile">
            <button className="workspace-profile-close" onClick={() => setProfileOpen(false)} aria-label="Close profile">
              <X size={17} />
            </button>
            <div className="workspace-profile-cover">
              <div className="workspace-profile-avatar" style={profile?.profile_image ? { backgroundImage: `url(${profile.profile_image})` } : undefined}>{!profile?.profile_image && (profile?.display_name?.slice(0, 1) || "S")}</div>
              <span className="workspace-profile-status">PERSONAL PROFILE</span>
            </div>
            {profileLoading ? (
              <div className="workspace-profile-loading">Loading your profile…</div>
            ) : profileError ? (
              <div className="workspace-profile-loading">{profileError}</div>
            ) : profileEditing ? (
              <div className="workspace-profile-body workspace-profile-editor">
                <div className="workspace-profile-editor-head"><div><div className="dash-eyebrow">EDIT YOUR PROFILE</div><h2>Make it yours.</h2></div><label className="profile-photo-upload"><Camera size={15} /> Change photo<input type="file" accept="image/*" onChange={readProfileImage} /></label></div>
                <label className="profile-field"><span>Display name</span><input value={profileDraft.display_name} onChange={(event) => setProfileDraft((draft) => ({ ...draft, display_name: event.target.value }))} placeholder="Your name" /></label>
                <div className="profile-list-field"><div className="profile-list-label"><span>Goals</span><button type="button" onClick={() => addProfileListItem("goals")}><Plus size={13} /> Add goal</button></div>{profileDraft.goals.map((goal, index) => <input key={`goal-${index}`} value={goal} onChange={(event) => updateProfileList("goals", index, event.target.value)} placeholder="e.g. Build a portfolio" />)}</div>
                <div className="profile-list-field"><div className="profile-list-label"><span>Skills</span><button type="button" onClick={() => addProfileListItem("skills")}><Plus size={13} /> Add skill</button></div>{profileDraft.skills.map((skill, index) => <input key={`skill-${index}`} value={skill} onChange={(event) => updateProfileList("skills", index, event.target.value)} placeholder="e.g. React" />)}</div>
                <div className="workspace-profile-form-actions"><button className="profile-cancel" onClick={() => setProfileEditing(false)}>Cancel</button><button className="profile-save" onClick={saveProfile} disabled={profileSaving}><Save size={14} /> {profileSaving ? "Saving…" : "Save changes"}</button></div>
              </div>
            ) : (
              <div className="workspace-profile-body">
                <div className="workspace-profile-heading">
                  <div>
                    <div className="dash-eyebrow">YOUR IDENTITY</div>
                    <h2>{profile?.display_name || "Student"}</h2>
                    <p>@{profile?.username || "demo-student"}</p>
                  </div>
                  <button className="workspace-profile-edit" onClick={beginProfileEdit}>
                    Edit profile <ArrowRight size={13} />
                  </button>
                </div>
                <p className="workspace-profile-headline">{profile?.headline || "Building a thoughtful career, one small step at a time."}</p>
                {(profile?.goals?.length || profile?.skills?.length) ? <div className="workspace-profile-tags"><div>{profile?.goals?.map((goal) => <span key={goal}>Goal · {goal}</span>)}</div><div>{profile?.skills?.map((skill) => <span key={skill}>Skill · {skill}</span>)}</div></div> : null}
                <div className="workspace-profile-stats">
                  <div><strong>{profile?.group_count ?? 0}</strong><span>Communities</span></div>
                  <div><strong>{profile?.post_count ?? 0}</strong><span>Posts</span></div>
                  <div><strong>Public</strong><span>Profile</span></div>
                </div>
                <div className="workspace-profile-qr">
                  <div><div className="dash-eyebrow">YOUR PROFILE QR</div><b>Share your personal profile</b><small>Anyone who scans this code can open your profile.</small></div>
                  <QRCodeSVG value={profile?.qr_payload || "carriercompass://profile/demo-student"} size={92} bgColor="transparent" fgColor="currentColor" />
                </div>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
