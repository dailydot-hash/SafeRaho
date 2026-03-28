import "@/App.css";
import { useEffect, useMemo, useState } from "react";
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  Bell,
  CalendarDays,
  CalendarClock,
  CheckCircle2,
  Clock3,
  Crown,
  Flame,
  Gem,
  Globe,
  HeartPulse,
  Home,
  LogOut,
  MessageCircle,
  PhoneCall,
  Smile,
  Send,
  Shield,
  User,
  UserCircle2,
  Users,
} from "lucide-react";
import { toast, Toaster } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, getApiErrorMessage } from "@/lib/api";
import { checkinTimeOptions, relationshipOptions, translations } from "@/lib/translations";

const LANDING_CAROUSEL_IMAGES = [
  {
    src: "https://images.unsplash.com/photo-1567122087721-47b09b61e1d1?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1ODB8MHwxfHNlYXJjaHwxfHxpbmRpYW4lMjBmYW1pbHklMjB0b2dldGhlciUyMHNtaWxpbmd8ZW58MHx8fHwxNzcyOTU4ODYzfDA&ixlib=rb-4.1.0&q=85",
    alt: "Indian parents with children smiling outdoors",
  },
  {
    src: "https://images.unsplash.com/photo-1640745690743-4599f8212b87?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwyfHxpbmRpYW4lMjBlbGRlcmx5JTIwY291cGxlJTIwc21pbGluZ3xlbnwwfHx8fDE3NzI5NTg4Njh8MA&ixlib=rb-4.1.0&q=85",
    alt: "Elderly Indian couple smiling warmly",
  },
  {
    src: "https://images.unsplash.com/photo-1769618097083-48516fc6e23a?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1ODB8MHwxfHNlYXJjaHwzfHxpbmRpYW4lMjBmYW1pbHklMjB0b2dldGhlciUyMHNtaWxpbmd8ZW58MHx8fHwxNzcyOTU4ODYzfDA&ixlib=rb-4.1.0&q=85",
    alt: "Indian family and friends together with positive vibe",
  },
  {
    src: "https://images.unsplash.com/photo-1591062182630-2cae7655ed1b?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1Nzh8MHwxfHNlYXJjaHwzfHxpbmRpYW4lMjB5b3VuZyUyMHByb2Zlc3Npb25hbHMlMjBncm91cHxlbnwwfHx8fDE3NzI5NTg4Njl8MA&ixlib=rb-4.1.0&q=85",
    alt: "Young Indian professionals in a positive moment",
  },
  {
    src: "https://images.unsplash.com/photo-1558023598-0afa967eac90?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Njl8MHwxfHNlYXJjaHwxfHxpbmRpYW4lMjBzdHVkZW50cyUyMGhvc3RlbCUyMGZyaWVuZHN8ZW58MHx8fHwxNzcyOTU4ODcxfDA&ixlib=rb-4.1.0&q=85",
    alt: "Students from hostel group smiling together",
  },
];

const storeAuth = (token, user) => {
  localStorage.setItem("saferaho_token", token);
  localStorage.setItem("saferaho_user", JSON.stringify(user));
};

const clearAuth = () => {
  localStorage.removeItem("saferaho_token");
  localStorage.removeItem("saferaho_user");
};

const getStoredUser = () => {
  const raw = localStorage.getItem("saferaho_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
};

const toDisplayTime = (timeValue = "21:00") => {
  const [hh, mm] = timeValue.split(":").map(Number);
  const suffix = hh >= 12 ? "PM" : "AM";
  const hour = hh % 12 || 12;
  return `${hour}:${String(mm).padStart(2, "0")} ${suffix}`;
};

const getMissedState = (lastCheckin) => {
  if (!lastCheckin) return { missedDays: 0, hours: 0 };
  const last = new Date(lastCheckin);
  const diffHours = (Date.now() - last.getTime()) / (1000 * 60 * 60);
  if (diffHours < 24) return { missedDays: 0, hours: diffHours };
  if (diffHours < 48) return { missedDays: 1, hours: diffHours };
  return { missedDays: 2, hours: diffHours };
};

const relationshipLabel = {
  Mother: "Mother",
  Father: "Father",
  Spouse: "Spouse",
  Friend: "Friend",
  Sibling: "Sibling",
  Other: "Other",
};

const emergencyNumbers = [
  { id: "police", label: "Police", number: "100" },
  { id: "ambulance", label: "Ambulance", number: "102" },
  { id: "women", label: "Women Helpline", number: "1090" },
  { id: "fire", label: "Fire", number: "101" },
];

const moodOptions = [
  { key: "happy", emoji: "😊", en: "Happy", hi: "खुश" },
  { key: "neutral", emoji: "😐", en: "Neutral", hi: "नॉर्मल" },
  { key: "sad", emoji: "😔", en: "Sad", hi: "उदास" },
  { key: "angry", emoji: "😤", en: "Angry", hi: "गुस्सा" },
  { key: "tired", emoji: "😴", en: "Tired", hi: "थका हुआ" },
];

const getMoodMeta = (moodKey) => {
  return moodOptions.find((item) => item.key === moodKey) || null;
};

const MobileContainer = ({ children }) => (
  <div className="min-h-screen bg-slate-100 px-3 py-4 sm:px-6">
    <main className="saferaho-shell" data-testid="saferaho-main-shell">
      {children}
    </main>
  </div>
);

const ProtectedRoute = ({ user, children }) => {
  if (!user) return <Navigate to="/auth" replace />;
  return children;
};

const BottomNav = ({ language }) => {
  const t = translations[language];
  const location = useLocation();

  const items = [
    { to: "/dashboard", icon: Home, label: t.home, testid: "bottom-nav-home-link" },
    { to: "/contacts", icon: Users, label: t.contacts, testid: "bottom-nav-contacts-link" },
    { to: "/messages", icon: MessageCircle, label: t.messages, testid: "bottom-nav-messages-link" },
    { to: "/profile", icon: User, label: t.profile, testid: "bottom-nav-profile-link" },
  ];

  return (
    <nav className="saferaho-bottom-nav" data-testid="bottom-navigation-bar">
      {items.map((item) => {
        const active = location.pathname === item.to || (item.to === "/messages" && location.pathname.startsWith("/messages"));
        return (
          <Link
            key={item.to}
            data-testid={item.testid}
            className={`saferaho-nav-item ${active ? "active" : ""}`}
            to={item.to}
          >
            <item.icon size={18} />
            <span>{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
};

const Layout = ({ user, title, children }) => (
  <MobileContainer>
    <header className="mb-5 flex items-center justify-between" data-testid="screen-header">
      <div>
        <p className="text-sm text-slate-500" data-testid="screen-header-greeting">
          {translations[user.preferred_language].dashboardGreeting}, {user.full_name}
        </p>
        <h1 className="font-heading text-2xl font-bold text-slate-900" data-testid="screen-header-title">
          {title}
        </h1>
      </div>
      <Shield className="text-emerald-600" data-testid="screen-header-icon" />
    </header>
    <section className="pb-20" data-testid="screen-content-section">
      {children}
    </section>
    <BottomNav language={user.preferred_language} />
  </MobileContainer>
);

const LandingPage = ({ language, setLanguage }) => {
  const t = translations[language];
  const [activeSlide, setActiveSlide] = useState(0);

  useEffect(() => {
    const sliderInterval = setInterval(() => {
      setActiveSlide((previous) => (previous + 1) % LANDING_CAROUSEL_IMAGES.length);
    }, 2000);
    return () => clearInterval(sliderInterval);
  }, []);

  const landingFeatures =
    language === "hi"
      ? [
          { icon: Shield, text: "हर रात एक सुरक्षित check-in" },
          { icon: Bell, text: "2 दिन मिस? परिवार को तुरंत अलर्ट" },
          { icon: HeartPulse, text: "परिवार को रोज़ की शांति" },
        ]
      : [
          { icon: Shield, text: "One safe check-in every night" },
          { icon: Bell, text: "Miss 2 days? Family gets alerted" },
          { icon: HeartPulse, text: "Daily peace of mind for family" },
        ];

  return (
    <MobileContainer>
      <section className="landing-screen space-y-6" data-testid="landing-screen">
        <header className="flex items-center justify-between" data-testid="landing-header-row">
          <div className="landing-logo-badge" data-testid="landing-logo-badge">
            <Shield size={14} />
            <span>{t.appName}</span>
          </div>
          <div className="flex gap-2" data-testid="landing-language-toggle-group">
            <button
              className={`landing-language-chip ${language === "en" ? "active" : ""}`}
              data-testid="landing-language-english-button"
              onClick={() => setLanguage("en")}
              type="button"
            >
              English
            </button>
            <button
              className={`landing-language-chip ${language === "hi" ? "active" : ""}`}
              data-testid="landing-language-hindi-button"
              onClick={() => setLanguage("hi")}
              type="button"
            >
              हिंदी
            </button>
          </div>
        </header>

        <div className="landing-carousel" data-testid="landing-hero-image-wrapper">
          {LANDING_CAROUSEL_IMAGES.map((item, index) => (
            <img
              key={item.src}
              alt={item.alt}
              className={`landing-carousel-image ${index === activeSlide ? "active" : ""}`}
              src={item.src}
              data-testid={`landing-carousel-image-${index}`}
            />
          ))}
          <div className="landing-carousel-overlay" />
          <p className="absolute bottom-4 left-4 right-4 text-sm font-semibold text-white" data-testid="landing-hero-tagline">
            {t.heroTagline}
          </p>
          <div className="landing-carousel-dots" data-testid="landing-carousel-dots">
            {LANDING_CAROUSEL_IMAGES.map((item, index) => (
              <button
                key={item.alt}
                aria-label={`Slide ${index + 1}`}
                className={`landing-dot ${index === activeSlide ? "active" : ""}`}
                data-testid={`landing-carousel-dot-${index}`}
                onClick={() => setActiveSlide(index)}
                type="button"
              />
            ))}
          </div>
        </div>

        <div className="space-y-3" data-testid="landing-title-wrapper">
          <h1 className="font-heading text-4xl font-bold text-slate-900" data-testid="landing-main-title">
            {t.heroTitle}
          </h1>
          <p className="text-base text-slate-600" data-testid="landing-subtitle">
            {t.heroSubtitle}
          </p>
        </div>

        <div className="space-y-2" data-testid="landing-features-list">
          {landingFeatures.map((feature, index) => (
            <div
              key={feature.text}
              className="landing-feature-item"
              data-testid={`landing-feature-item-${index}`}
            >
              <feature.icon className="text-emerald-700" size={16} />
              <span data-testid={`landing-feature-text-${index}`}>{feature.text}</span>
            </div>
          ))}
        </div>

        <div className="space-y-3" data-testid="landing-action-wrapper">
          <Link to="/auth" data-testid="landing-get-started-link">
            <Button className="saferaho-primary-button landing-cta-button w-full" data-testid="landing-get-started-button">
              {t.getStarted}
            </Button>
          </Link>
          <Link className="block text-center text-sm text-slate-600 underline" to="/privacy" data-testid="landing-privacy-link">
            {t.privacy}
          </Link>
        </div>
      </section>
    </MobileContainer>
  );
};

const AuthPage = ({ language, setLanguage, onAuthSuccess }) => {
  const t = translations[language];
  const navigate = useNavigate();
  const [authMode, setAuthMode] = useState("signup");
  const [mobile, setMobile] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const routeByUserState = async (user) => {
    try {
      const contacts = await api.get("/contacts");
      const hasContacts = contacts.data.length > 0;
      if (!hasContacts) return "/onboarding/contacts";
      if (!user.notifications_enabled) return "/onboarding/notifications";
      if (!user.checkin_setup_done) return "/onboarding/checkin-time";
      return "/dashboard";
    } catch {
      return "/dashboard";
    }
  };

  const sendOtp = async () => {
    setLoading(true);
    try {
      const response = await api.post("/auth/signup-mobile", { phone: mobile });
      if (response.data.test_otp) {
        sessionStorage.setItem("saferaho_test_otp", response.data.test_otp);
      }
      toast.success("OTP sent successfully");
      navigate(`/otp?phone=${encodeURIComponent(mobile)}&lang=${language}`);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  const handleEmailSubmit = async () => {
    if (authMode === "signup" && password !== confirmPassword) {
      toast.error("Passwords do not match");
      return;
    }

    setLoading(true);
    try {
      const endpoint = authMode === "signup" ? "/auth/signup-email" : "/auth/login";
      const payload =
        authMode === "signup"
          ? { full_name: fullName, email, password, preferred_language: language }
          : { email, password };

      const response = await api.post(endpoint, payload);
      onAuthSuccess(response.data.token, response.data.user);
      const destination = await routeByUserState(response.data.user);
      navigate(destination);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <MobileContainer>
      <section className="space-y-5" data-testid="auth-screen">
        <div className="flex items-center justify-between" data-testid="auth-screen-top-bar">
          <h1 className="font-heading text-2xl font-bold text-slate-900" data-testid="auth-title">
            {t.authTitle}
          </h1>
          <Button
            data-testid="auth-language-toggle-button"
            onClick={() => setLanguage(language === "en" ? "hi" : "en")}
            variant="ghost"
          >
            {t.switchLanguage}
          </Button>
        </div>

        <Card data-testid="auth-card">
          <CardContent className="space-y-4 pt-6">
            <Tabs defaultValue="mobile" data-testid="auth-method-tabs">
              <TabsList className="grid w-full grid-cols-2" data-testid="auth-method-tabs-list">
                <TabsTrigger value="mobile" data-testid="auth-mobile-tab-trigger">
                  {t.mobileTab}
                </TabsTrigger>
                <TabsTrigger value="email" data-testid="auth-email-tab-trigger">
                  {t.emailTab}
                </TabsTrigger>
              </TabsList>

              <TabsContent className="space-y-3" value="mobile" data-testid="auth-mobile-tab-content">
                {authMode === "signup" && (
                  <Input
                    className="h-12"
                    data-testid="auth-mobile-fullname-input"
                    onChange={(event) => setFullName(event.target.value)}
                    placeholder={t.fullName}
                    value={fullName}
                  />
                )}
                <div className="flex gap-2" data-testid="auth-mobile-number-group">
                  <span className="inline-flex h-12 items-center rounded-xl border border-slate-200 px-3" data-testid="auth-country-code-label">
                    +91
                  </span>
                  <Input
                    className="h-12"
                    data-testid="auth-mobile-number-input"
                    onChange={(event) => setMobile(event.target.value)}
                    placeholder={t.phoneNumber}
                    value={mobile}
                  />
                </div>
                <Button
                  className="saferaho-primary-button w-full"
                  data-testid="auth-send-otp-button"
                  disabled={loading}
                  onClick={sendOtp}
                >
                  {loading ? "..." : t.sendOtp}
                </Button>
              </TabsContent>

              <TabsContent className="space-y-3" value="email" data-testid="auth-email-tab-content">
                {authMode === "signup" && (
                  <Input
                    className="h-12"
                    data-testid="auth-email-fullname-input"
                    onChange={(event) => setFullName(event.target.value)}
                    placeholder={t.fullName}
                    value={fullName}
                  />
                )}
                <Input
                  className="h-12"
                  data-testid="auth-email-input"
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder={t.email}
                  type="email"
                  value={email}
                />
                <Input
                  className="h-12"
                  data-testid="auth-password-input"
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={t.password}
                  type="password"
                  value={password}
                />
                {authMode === "signup" && (
                  <Input
                    className="h-12"
                    data-testid="auth-confirm-password-input"
                    onChange={(event) => setConfirmPassword(event.target.value)}
                    placeholder={t.confirmPassword}
                    type="password"
                    value={confirmPassword}
                  />
                )}
                <Button
                  className="saferaho-primary-button w-full"
                  data-testid="auth-email-continue-button"
                  disabled={loading}
                  onClick={handleEmailSubmit}
                >
                  {loading ? "..." : t.continue}
                </Button>
              </TabsContent>
            </Tabs>

            <button
              className="w-full text-sm text-emerald-700 underline"
              data-testid="auth-mode-toggle-button"
              onClick={() => setAuthMode(authMode === "signup" ? "login" : "signup")}
              type="button"
            >
              {authMode === "signup" ? t.alreadyAccount : t.noAccount}
            </button>
          </CardContent>
        </Card>
      </section>
    </MobileContainer>
  );
};

const OTPPage = ({ setLanguage, onAuthSuccess }) => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const phone = searchParams.get("phone") || "";
  const lang = searchParams.get("lang") || "en";
  const [otp, setOtp] = useState("");
  const [fullName, setFullName] = useState("");
  const [timer, setTimer] = useState(60);
  const [loading, setLoading] = useState(false);
  const testOtp = sessionStorage.getItem("saferaho_test_otp");
  const t = translations[lang];

  useEffect(() => {
    setLanguage(lang);
  }, [lang, setLanguage]);

  useEffect(() => {
    if (timer <= 0) return undefined;
    const interval = setInterval(() => setTimer((value) => value - 1), 1000);
    return () => clearInterval(interval);
  }, [timer]);

  const routeByUserState = async (user) => {
    try {
      const contacts = await api.get("/contacts");
      const hasContacts = contacts.data.length > 0;
      if (!hasContacts) return "/onboarding/contacts";
      if (!user.notifications_enabled) return "/onboarding/notifications";
      if (!user.checkin_setup_done) return "/onboarding/checkin-time";
      return "/dashboard";
    } catch {
      return "/dashboard";
    }
  };

  const verifyOtp = async () => {
    setLoading(true);
    try {
      const response = await api.post("/auth/verify-otp", {
        phone,
        otp,
        full_name: fullName,
        preferred_language: lang,
      });
      onAuthSuccess(response.data.token, response.data.user);
      const destination = await routeByUserState(response.data.user);
      navigate(destination);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  const resendOtp = async () => {
    try {
      const response = await api.post("/auth/signup-mobile", { phone });
      if (response.data.test_otp) {
        sessionStorage.setItem("saferaho_test_otp", response.data.test_otp);
      }
      setTimer(60);
      toast.success("OTP resent");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  return (
    <MobileContainer>
      <section className="space-y-5" data-testid="otp-screen">
        <h1 className="font-heading text-2xl font-bold" data-testid="otp-screen-title">
          {t.otpTitle}
        </h1>
        <p className="text-sm text-slate-600" data-testid="otp-screen-subtitle">
          {t.otpSubtitle} <span className="font-medium">{phone}</span>
        </p>
        {testOtp && (
          <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-700" data-testid="otp-test-hint">
            Test OTP: {testOtp}
          </p>
        )}
        <Input
          className="h-14 text-center text-2xl tracking-[0.45em]"
          data-testid="otp-input"
          maxLength={6}
          onChange={(event) => setOtp(event.target.value.replace(/\D/g, ""))}
          placeholder="_ _ _ _ _ _"
          value={otp}
        />
        <Input
          className="h-12"
          data-testid="otp-full-name-input"
          onChange={(event) => setFullName(event.target.value)}
          placeholder={t.fullName}
          value={fullName}
        />
        <Button className="saferaho-primary-button w-full" data-testid="otp-verify-button" disabled={loading} onClick={verifyOtp}>
          {loading ? "..." : t.verify}
        </Button>
        <button
          className="text-sm text-emerald-700 underline"
          data-testid="otp-resend-button"
          disabled={timer > 0}
          onClick={resendOtp}
          type="button"
        >
          {timer > 0 ? `${t.resendOtp} (${timer}s)` : t.resendOtp}
        </button>
      </section>
    </MobileContainer>
  );
};

const ContactsPage = ({ user, setUser, onboarding = false }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();
  const [contacts, setContacts] = useState([]);
  const [loading, setLoading] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState({ contact_name: "", contact_phone: "", relationship: "Mother", whatsapp_enabled: false });

  const maxAllowed = user.is_premium ? null : 3;

  const loadContacts = async () => {
    try {
      const response = await api.get("/contacts");
      setContacts(response.data);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  useEffect(() => {
    loadContacts();
  }, [user.user_id, user.is_premium]);

  const saveContact = async () => {
    setLoading(true);
    try {
      if (editingId) {
        await api.put(`/contacts/${editingId}`, form);
      } else {
        await api.post("/contacts", form);
      }
      setForm({ contact_name: "", contact_phone: "", relationship: "Mother", whatsapp_enabled: false });
      setEditingId(null);
      await loadContacts();
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  const removeContact = async (contactId) => {
    try {
      await api.delete(`/contacts/${contactId}`);
      await loadContacts();
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  const continueFlow = async () => {
    if (contacts.length < 1) {
      toast.error("Add at least one emergency contact");
      return;
    }
    if (onboarding) {
      navigate("/onboarding/notifications");
      return;
    }
    const profile = await api.get("/user/profile");
    setUser(profile.data);
  };

  return (
    <Layout title={t.contacts} user={user}>
      <Card className="mb-4" data-testid="contacts-summary-card">
        <CardHeader>
          <CardTitle data-testid="contacts-main-title">{t.contactsTitle}</CardTitle>
          <CardDescription data-testid="contacts-plan-limit-description">
            {user.is_premium ? "Premium: Unlimited contacts" : "Free: up to 3 contacts"}
          </CardDescription>
        </CardHeader>
        <CardContent data-testid="contacts-count-wrapper">
          <p className="text-sm text-slate-700" data-testid="contacts-count-text">
            {user.is_premium ? `${contacts.length} contacts added` : `${contacts.length}/${maxAllowed} contacts added`}
          </p>
        </CardContent>
      </Card>

      <div className="mb-4 space-y-3" data-testid="contacts-list-section">
        {contacts.map((contact) => (
          <Card key={contact.id} className="border border-slate-200" data-testid={`contact-card-${contact.id}`}>
            <CardContent className="space-y-2 p-4">
              <p className="font-semibold" data-testid={`contact-name-${contact.id}`}>
                {contact.contact_name}
              </p>
              <p className="text-sm text-slate-600" data-testid={`contact-phone-${contact.id}`}>
                {contact.contact_phone}
              </p>
              <p className="text-xs text-slate-500" data-testid={`contact-relationship-${contact.id}`}>
                {relationshipLabel[contact.relationship]}
              </p>
              {!contact.message_enabled && (
                <span
                  className="inline-flex w-fit rounded-full bg-amber-100 px-2 py-1 text-[10px] font-semibold text-amber-700"
                  data-testid={`contact-not-on-saferaho-badge-${contact.id}`}
                >
                  Not on SafeRaho
                </span>
              )}
              <div className="flex gap-2">
                <Button
                  className="rounded-xl"
                  data-testid={`contact-message-button-${contact.id}`}
                  onClick={() => navigate(contact.message_enabled ? `/messages/${contact.id}` : `/messages/invite/${contact.id}`)}
                  size="sm"
                  variant="secondary"
                >
                  <MessageCircle className="mr-1" size={14} />
                  {contact.message_enabled ? t.message : "Invite"}
                </Button>
                <Button
                  className="rounded-xl"
                  data-testid={`contact-edit-button-${contact.id}`}
                  onClick={() => {
                    setEditingId(contact.id);
                    setForm({
                      contact_name: contact.contact_name,
                      contact_phone: contact.contact_phone,
                      relationship: contact.relationship,
                      whatsapp_enabled: contact.whatsapp_enabled,
                    });
                  }}
                  size="sm"
                  variant="outline"
                >
                  Edit
                </Button>
                <Button
                  className="rounded-xl"
                  data-testid={`contact-delete-button-${contact.id}`}
                  onClick={() => removeContact(contact.id)}
                  size="sm"
                  variant="destructive"
                >
                  Delete
                </Button>
              </div>
              {!contact.message_enabled && (
                <p className="text-xs text-slate-500" data-testid={`contact-message-lock-note-${contact.id}`}>
                  🔗 Invite to SafeRaho
                </p>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="mb-4" data-testid="contacts-emergency-numbers-card">
        <CardHeader>
          <CardTitle data-testid="contacts-emergency-numbers-title">{t.emergencyNumbers}</CardTitle>
          <CardDescription data-testid="contacts-emergency-numbers-description">
            Quick dial numbers. These do not count towards contact limits.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-2" data-testid="contacts-emergency-numbers-grid">
          {emergencyNumbers.map((line) => (
            <a
              key={line.id}
              className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-medium"
              data-testid={`emergency-number-link-${line.id}`}
              href={`tel:${line.number}`}
            >
              <span>{line.label}</span>
              <span className="inline-flex items-center gap-1 text-emerald-700">
                <PhoneCall size={14} />
                {line.number}
              </span>
            </a>
          ))}
        </CardContent>
      </Card>

      <Card data-testid="contact-form-card">
        <CardContent className="space-y-3 pt-6">
          <Input
            className="h-12"
            data-testid="contact-form-name-input"
            onChange={(event) => setForm((prev) => ({ ...prev, contact_name: event.target.value }))}
            placeholder={t.fullName}
            value={form.contact_name}
          />
          <Input
            className="h-12"
            data-testid="contact-form-phone-input"
            onChange={(event) => setForm((prev) => ({ ...prev, contact_phone: event.target.value }))}
            placeholder="+91XXXXXXXXXX"
            value={form.contact_phone}
          />
          <Select
            onValueChange={(value) => setForm((prev) => ({ ...prev, relationship: value }))}
            value={form.relationship}
          >
            <SelectTrigger className="h-12" data-testid="contact-form-relationship-select-trigger">
              <SelectValue placeholder={t.relationship} />
            </SelectTrigger>
            <SelectContent data-testid="contact-form-relationship-options">
              {relationshipOptions.map((item) => (
                <SelectItem key={item} value={item} data-testid={`contact-relationship-option-${item.toLowerCase()}`}>
                  {item}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <label className="flex items-center gap-2 text-sm" data-testid="contact-form-whatsapp-row">
            <Checkbox
              checked={form.whatsapp_enabled}
              data-testid="contact-form-whatsapp-checkbox"
              disabled={!user.is_premium}
              onCheckedChange={(checked) => setForm((prev) => ({ ...prev, whatsapp_enabled: Boolean(checked) }))}
            />
            <span data-testid="contact-form-whatsapp-label">{t.whatsappEnabled}</span>
          </label>

          <Button
            className="saferaho-primary-button w-full"
            data-testid="contact-form-save-button"
            disabled={loading || (!editingId && maxAllowed !== null && contacts.length >= maxAllowed)}
            onClick={saveContact}
          >
            {loading ? "..." : t.saveContact}
          </Button>
        </CardContent>
      </Card>

      {onboarding && (
        <Button className="mt-4 w-full rounded-xl" data-testid="contacts-continue-button" onClick={continueFlow} variant="outline">
          {t.continue}
        </Button>
      )}
    </Layout>
  );
};

const MessagesPage = ({ user }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();
  const location = useLocation();
  const [threads, setThreads] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadThreads = async () => {
    try {
      const response = await api.get("/messages/threads");
      setThreads(response.data);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadThreads();
    const interval = setInterval(loadThreads, 3000);
    return () => clearInterval(interval);
  }, [user.user_id]);

  useEffect(() => {
    loadThreads();
  }, [location.pathname]);

  useEffect(() => {
    const onFocus = () => loadThreads();
    const onVisibility = () => {
      if (!document.hidden) loadThreads();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  const openThread = (thread) => {
    navigate(thread.message_enabled ? `/messages/${thread.contact_id}` : `/messages/invite/${thread.contact_id}`);
  };

  return (
    <Layout title={t.messages} user={user}>
      <Card className="mb-4" data-testid="messages-limit-card">
        <CardContent className="p-4">
          <p className="text-sm text-slate-600" data-testid="messages-limit-info-text">
            {user.is_premium ? "Premium: showing up to 1 year messages" : "Free: showing last 30 days messages"}
          </p>
        </CardContent>
      </Card>

      <div className="space-y-3" data-testid="messages-thread-list">
        {threads.map((thread) => (
          <Card
            key={thread.contact_id}
            className="cursor-pointer border border-slate-200 transition hover:border-emerald-200"
            data-testid={`messages-thread-card-${thread.contact_id}`}
            onClick={() => openThread(thread)}
          >
            <CardContent className="p-4">
              <div className="flex items-start gap-3">
                <div
                  className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-100 text-sm font-bold text-emerald-700"
                  data-testid={`messages-thread-avatar-${thread.contact_id}`}
                >
                  {thread.avatar_seed}
                </div>
                <div className="flex-1 space-y-1">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold" data-testid={`messages-thread-name-${thread.contact_id}`}>
                        {thread.contact_name}
                      </p>
                      <p className="text-xs text-slate-500" data-testid={`messages-thread-phone-${thread.contact_id}`}>
                        {thread.contact_phone}
                      </p>
                    </div>
                    {thread.last_message_timestamp && (
                      <span className="text-[11px] text-slate-400" data-testid={`messages-thread-time-${thread.contact_id}`}>
                        {new Date(thread.last_message_timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </span>
                    )}
                  </div>

                  {thread.message_enabled ? (
                    <div className="flex items-center justify-between" data-testid={`messages-thread-preview-row-${thread.contact_id}`}>
                      <p className="text-sm text-slate-600" data-testid={`messages-thread-last-message-${thread.contact_id}`}>
                        {thread.last_message_content || "No messages yet"}
                      </p>
                      {thread.unread_count > 0 && (
                        <span
                          className="rounded-full bg-emerald-600 px-2 py-0.5 text-xs font-semibold text-white"
                          data-testid={`messages-thread-unread-count-${thread.contact_id}`}
                        >
                          {thread.unread_count}
                        </span>
                      )}
                    </div>
                  ) : (
                    <div className="space-y-1" data-testid={`messages-thread-invite-row-${thread.contact_id}`}>
                      <span
                        className="inline-flex rounded-full bg-amber-100 px-2 py-1 text-[10px] font-semibold text-amber-700"
                        data-testid={`messages-thread-not-on-saferaho-badge-${thread.contact_id}`}
                      >
                        Not on SafeRaho
                      </span>
                      <p className="text-sm text-slate-600" data-testid={`messages-thread-invite-text-${thread.contact_id}`}>
                        🔗 Invite to SafeRaho
                      </p>
                    </div>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>
        ))}

        {!loading && threads.length === 0 && (
          <Card data-testid="messages-empty-state-card">
            <CardContent className="p-4">
              <p className="text-sm text-slate-600" data-testid="messages-empty-state-text">
                Add emergency contacts to start chats and invites.
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </Layout>
  );
};

const InviteContactPage = ({ user }) => {
  const { contactId } = useParams();
  const navigate = useNavigate();
  const [contact, setContact] = useState(null);
  const [inviting, setInviting] = useState(false);

  useEffect(() => {
    const loadContact = async () => {
      try {
        const response = await api.get("/messages/threads");
        const match = response.data.find((item) => item.contact_id === contactId);
        setContact(match || null);
      } catch (error) {
        toast.error(getApiErrorMessage(error));
      }
    };
    loadContact();
  }, [contactId]);

  const sendInvite = async (channel) => {
    setInviting(true);
    try {
      const response = await api.post(`/messages/invite/${contactId}`, { channel });
      window.open(response.data.invite_url, "_blank", "noopener,noreferrer");
      toast.success(`Invite ready via ${channel}`);
      setTimeout(() => navigate("/messages"), 250);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setInviting(false);
    }
  };

  return (
    <MobileContainer>
      <section className="space-y-4" data-testid="invite-screen">
        <Button className="rounded-xl" data-testid="invite-back-button" onClick={() => navigate("/messages")} variant="outline">
          Back to Messages
        </Button>

        <Card data-testid="invite-main-card">
          <CardHeader>
            <CardTitle data-testid="invite-main-title">Invite to SafeRaho</CardTitle>
            <CardDescription data-testid="invite-main-description">
              {contact?.contact_name || "This contact"} is not on SafeRaho yet. Invite them to chat securely.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Button
              className="saferaho-primary-button w-full"
              data-testid="invite-whatsapp-button"
              disabled={inviting}
              onClick={() => sendInvite("whatsapp")}
            >
              Invite via WhatsApp
            </Button>
            <Button
              className="w-full rounded-xl"
              data-testid="invite-sms-button"
              disabled={inviting}
              onClick={() => sendInvite("sms")}
              variant="outline"
            >
              Invite via SMS
            </Button>
          </CardContent>
        </Card>
      </section>
    </MobileContainer>
  );
};

const ChatPage = ({ user }) => {
  const { contactId } = useParams();
  const navigate = useNavigate();
  const [messages, setMessages] = useState([]);
  const [contactMeta, setContactMeta] = useState(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);

  const loadChat = async () => {
    try {
      const [messagesResponse, threadsResponse] = await Promise.all([
        api.get(`/messages/contact/${contactId}`),
        api.get("/messages/threads"),
      ]);
      setMessages(messagesResponse.data);
      const match = threadsResponse.data.find((thread) => thread.contact_id === contactId);
      setContactMeta(match || null);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadChat();
    const interval = setInterval(loadChat, 3000);
    return () => clearInterval(interval);
  }, [contactId, user.user_id]);

  const sendMessage = async () => {
    if (!draft.trim()) return;
    setSending(true);
    try {
      await api.post(`/messages/contact/${contactId}`, { content: draft.trim() });
      setDraft("");
      await loadChat();
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setSending(false);
    }
  };

  const messageStatusMeta = (message) => {
    if (!message.delivered_status) {
      return { icon: "✓", className: "text-emerald-100" };
    }
    if (message.read_status) {
      return { icon: "✓✓", className: "text-sky-200" };
    }
    return { icon: "✓✓", className: "text-emerald-100" };
  };

  return (
    <MobileContainer>
      <section className="flex h-[86vh] flex-col" data-testid="chat-fullscreen">
        <header className="mb-3 flex items-center justify-between" data-testid="chat-header">
          <Button className="rounded-xl" data-testid="chat-back-button" onClick={() => navigate("/messages")} variant="outline">
            Back
          </Button>
          <div className="text-right">
            <p className="font-semibold" data-testid="chat-contact-name-text">
              {contactMeta?.contact_name || "Contact"}
            </p>
            <p className="text-xs text-slate-500" data-testid="chat-contact-phone-text">
              {contactMeta?.contact_phone || ""}
            </p>
          </div>
        </header>

        <Card className="mb-3 flex-1" data-testid="chat-messages-card">
          <CardContent className="flex h-full flex-col gap-2 overflow-y-auto p-4" data-testid="chat-messages-list">
            {loading && (
              <p className="text-sm text-slate-500" data-testid="chat-loading-state">
                Loading messages...
              </p>
            )}

            {messages.map((message) => {
              const isMine = message.sender_id === user.user_id;
              const statusMeta = messageStatusMeta(message);
              return (
                <div
                  key={message.id}
                  className={`max-w-[88%] rounded-xl px-3 py-2 text-sm ${isMine ? "ml-auto bg-emerald-600 text-white" : "bg-slate-100 text-slate-800"}`}
                  data-testid={`chat-message-item-${message.id}`}
                >
                  <p data-testid={`chat-message-content-${message.id}`}>{message.content}</p>
                  <div className={`mt-1 flex items-center justify-end gap-1 text-[10px] ${isMine ? "text-emerald-100" : "text-slate-500"}`}>
                    <span data-testid={`chat-message-time-${message.id}`}>{new Date(message.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                    {isMine && (
                      <span className={statusMeta.className} data-testid={`chat-message-status-${message.id}`}>
                        {statusMeta.icon}
                      </span>
                    )}
                  </div>
                </div>
              );
            })}

            {!loading && messages.length === 0 && (
              <p className="text-sm text-slate-500" data-testid="chat-empty-state-text">
                No messages yet. Start the conversation.
              </p>
            )}
          </CardContent>
        </Card>

        <div className="flex items-center gap-2" data-testid="chat-input-row">
          <Input
            className="h-11"
            data-testid="chat-message-input"
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Type message"
            value={draft}
          />
          <Button className="h-11 rounded-xl" data-testid="chat-send-button" disabled={sending} onClick={sendMessage}>
            <Send size={16} />
          </Button>
        </div>
      </section>
    </MobileContainer>
  );
};

const NotificationsPage = ({ user, setUser }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();
  const [permission, setPermission] = useState(() => {
    if (typeof window !== "undefined" && "Notification" in window) {
      return window.Notification.permission;
    }
    return "unsupported";
  });
  const [loading, setLoading] = useState(false);

  const requestPermission = async () => {
    if (!("Notification" in window)) {
      toast.error("Notifications not supported in this browser");
      return;
    }
    setLoading(true);
    try {
      const result = await Notification.requestPermission();
      setPermission(result);

      const profile = await api.put("/user/profile", { notifications_enabled: result === "granted" });
      if (result === "granted") {
        await api.post("/notifications/register", { subscription_id: `test-sub-${profile.data.user_id}` });
        toast.success("Notifications enabled");
      } else {
        toast.error(t.notificationDenied);
      }
      setUser(profile.data);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout title={t.notificationsTitle} user={user}>
      <Card data-testid="notifications-card">
        <CardHeader>
          <CardTitle data-testid="notifications-title">{t.notificationsTitle}</CardTitle>
          <CardDescription data-testid="notifications-description">{t.notificationsBody}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-slate-600" data-testid="notifications-status-text">
            Status: {permission}
          </p>
          <Button
            className="saferaho-primary-button w-full"
            data-testid="notifications-enable-button"
            disabled={loading}
            onClick={requestPermission}
          >
            <Bell className="mr-2" size={16} />
            {loading ? "..." : t.enableNotifications}
          </Button>
          {permission === "denied" && (
            <p className="rounded-xl bg-orange-100 p-3 text-sm text-orange-800" data-testid="notifications-denied-warning">
              {t.notificationDenied}
            </p>
          )}
          <Button className="w-full rounded-xl" data-testid="notifications-continue-button" onClick={() => navigate("/onboarding/checkin-time")} variant="outline">
            {t.continue}
          </Button>
        </CardContent>
      </Card>
    </Layout>
  );
};

const CheckinSetupPage = ({ user, setUser }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();
  const [selectedTime, setSelectedTime] = useState(user.checkin_time || "21:00");
  const [loading, setLoading] = useState(false);

  const startUsingApp = async () => {
    setLoading(true);
    try {
      let profile;
      if (user.is_premium) {
        profile = await api.put("/user/checkin-time", { checkin_time: selectedTime });
      } else {
        profile = await api.put("/user/profile", { checkin_setup_done: true });
      }
      setUser(profile.data);
      navigate("/dashboard");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout title={t.checkinSetupTitle} user={user}>
      <Card data-testid="checkin-setup-card">
        <CardHeader>
          <CardTitle data-testid="checkin-setup-title">{t.checkinSetupTitle}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {user.is_premium ? (
            <Select onValueChange={setSelectedTime} value={selectedTime}>
              <SelectTrigger className="h-12" data-testid="checkin-setup-time-select-trigger">
                <SelectValue />
              </SelectTrigger>
              <SelectContent data-testid="checkin-setup-time-options">
                {checkinTimeOptions().map((option) => (
                  <SelectItem key={option} value={option} data-testid={`checkin-time-option-${option.replace(":", "-")}`}>
                    {toDisplayTime(option)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <div className="rounded-xl bg-slate-100 p-4" data-testid="checkin-setup-free-plan-message">
              <p className="text-sm text-slate-700" data-testid="checkin-setup-free-plan-text">
                Free plan users have fixed reminder at 9:00 PM.
              </p>
            </div>
          )}

          {!user.is_premium && (
            <Link to="/upgrade" data-testid="checkin-setup-upgrade-link">
              <Button className="w-full rounded-xl" data-testid="checkin-setup-upgrade-button" variant="outline">
                <Crown className="mr-2" size={16} />
                {t.upgrade}
              </Button>
            </Link>
          )}

          <Button className="saferaho-primary-button w-full" data-testid="checkin-setup-start-button" disabled={loading} onClick={startUsingApp}>
            {loading ? "..." : t.startUsing}
          </Button>
        </CardContent>
      </Card>
    </Layout>
  );
};

const DashboardPage = ({ user, setUser }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();
  const [pressing, setPressing] = useState(false);
  const [todayMood, setTodayMood] = useState(null);
  const [moodDialogOpen, setMoodDialogOpen] = useState(false);
  const [moodSaving, setMoodSaving] = useState(false);

  const missedInfo = useMemo(() => getMissedState(user.last_checkin_date), [user.last_checkin_date]);

  const refreshProfile = async () => {
    const profile = await api.get("/user/profile");
    setUser(profile.data);
    localStorage.setItem("saferaho_last_checkin_cache", profile.data.last_checkin_date || "");
  };

  const loadTodayMood = async () => {
    try {
      const response = await api.get("/mood/today");
      setTodayMood(response.data?.mood ? response.data : null);
    } catch {
      setTodayMood(null);
    }
  };

  const saveMood = async (moodKey) => {
    setMoodDialogOpen(false);
    setMoodSaving(true);
    try {
      const response = await api.post("/mood/today", { mood: moodKey });
      setTodayMood(response.data);
      toast.success("Mood recorded for today");
    } catch (error) {
      setMoodDialogOpen(true);
      toast.error(getApiErrorMessage(error));
    } finally {
      setMoodSaving(false);
    }
  };

  const doCheckin = async () => {
    setPressing(true);
    try {
      const response = await api.post("/checkin");
      toast.success(`${t.checkinSuccess} ${toDisplayTime(response.data.next_reminder)}`);
      await Promise.all([refreshProfile(), loadTodayMood()]);
      setMoodDialogOpen(true);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setTimeout(() => setPressing(false), 250);
    }
  };

  useEffect(() => {
    refreshProfile();
    loadTodayMood();
  }, []);

  const todayMoodMeta = getMoodMeta(todayMood?.mood);

  return (
    <Layout title={translations[user.preferred_language].home} user={user}>
      {missedInfo.missedDays === 1 && (
        <Card className="mb-4 border-orange-200 bg-orange-50" data-testid="dashboard-missed-warning-card">
          <CardContent className="space-y-2 p-4">
            <p className="text-sm font-semibold text-orange-800" data-testid="dashboard-missed-warning-title">
              {t.warningTitle}
            </p>
            <p className="text-xs text-orange-700" data-testid="dashboard-missed-warning-body">
              {t.warningBody}
            </p>
            <Button
              className="rounded-xl bg-orange-500 text-white hover:bg-orange-600"
              data-testid="dashboard-warning-checkin-now-button"
              onClick={() => navigate("/warning")}
            >
              {t.checkinNow}
            </Button>
          </CardContent>
        </Card>
      )}

      <div className="mb-6 flex justify-center" data-testid="dashboard-checkin-button-wrapper">
        <button
          className={`checkin-button ${pressing ? "pressed" : ""}`}
          data-testid="dashboard-main-checkin-button"
          onClick={doCheckin}
          type="button"
        >
          <span className="checkin-pulse-ring" />
          <HeartPulse className="mb-2" size={30} />
          <span className="text-center text-lg font-bold">{t.checkinButton}</span>
        </button>
      </div>

      <Card className="mb-3" data-testid="dashboard-mood-card">
        <CardContent className="p-4" data-testid="dashboard-mood-content">
          {todayMoodMeta ? (
            <p className="text-sm font-semibold text-slate-800" data-testid="dashboard-today-mood-text">
              {t.moodTodayLabel}: {todayMoodMeta.emoji} {user.preferred_language === "hi" ? todayMoodMeta.hi : todayMoodMeta.en}
            </p>
          ) : (
            <p className="text-sm text-slate-500" data-testid="dashboard-mood-prompt-text">
              {t.moodPromptHint}
            </p>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-3" data-testid="dashboard-stats-grid">
        <Card data-testid="dashboard-streak-card">
          <CardContent className="flex items-center gap-3 p-4">
            <CalendarClock className="text-emerald-600" size={20} />
            <div>
              <p className="text-xs text-slate-500" data-testid="dashboard-streak-label">
                {t.streak}
              </p>
              <p className="font-semibold" data-testid="dashboard-streak-value">
                {user.streak_count || 0} days
              </p>
            </div>
          </CardContent>
        </Card>
        <Card data-testid="dashboard-last-checkin-card">
          <CardContent className="flex items-center gap-3 p-4">
            <Clock3 className="text-emerald-600" size={20} />
            <div>
              <p className="text-xs text-slate-500" data-testid="dashboard-last-checkin-label">
                {t.lastCheckin}
              </p>
              <p className="font-semibold" data-testid="dashboard-last-checkin-value">
                {user.last_checkin_date ? new Date(user.last_checkin_date).toLocaleString() : "Not yet"}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card data-testid="dashboard-next-reminder-card">
          <CardContent className="flex items-center gap-3 p-4">
            <Bell className="text-emerald-600" size={20} />
            <div>
              <p className="text-xs text-slate-500" data-testid="dashboard-next-reminder-label">
                {t.nextReminder}
              </p>
              <p className="font-semibold" data-testid="dashboard-next-reminder-value">
                {toDisplayTime(user.checkin_time || "21:00")}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <Dialog open={moodDialogOpen} onOpenChange={setMoodDialogOpen}>
        <DialogContent className="max-w-sm rounded-2xl" data-testid="mood-dialog-content">
          <DialogHeader>
            <DialogTitle data-testid="mood-dialog-title">{t.moodPromptTitle}</DialogTitle>
            <DialogDescription data-testid="mood-dialog-description">
              Pick one mood for today.
            </DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-5 gap-2" data-testid="mood-dialog-options-grid">
            {moodOptions.map((mood) => {
              const active = todayMood?.mood === mood.key;
              return (
                <button
                  key={mood.key}
                  className={`rounded-xl border p-2 text-center transition ${active ? "border-emerald-500 bg-emerald-50" : "border-slate-200 hover:bg-slate-50"}`}
                  data-testid={`mood-option-button-${mood.key}`}
                  disabled={moodSaving}
                  onClick={() => saveMood(mood.key)}
                  type="button"
                >
                  <p className="text-xl" data-testid={`mood-option-emoji-${mood.key}`}>
                    {mood.emoji}
                  </p>
                  <p className="text-[10px] font-medium text-slate-600" data-testid={`mood-option-label-${mood.key}`}>
                    {user.preferred_language === "hi" ? mood.hi : mood.en}
                  </p>
                </button>
              );
            })}
          </div>
        </DialogContent>
      </Dialog>
    </Layout>
  );
};

const MissedWarningPage = ({ user, setUser }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();

  const checkinNow = async () => {
    try {
      await api.post("/checkin");
      const profile = await api.get("/user/profile");
      setUser(profile.data);
      toast.success("Check-in recorded");
      navigate("/dashboard");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  return (
    <Layout title={t.warningTitle} user={user}>
      <Card className="border-red-100 bg-red-50" data-testid="warning-screen-card">
        <CardHeader>
          <CardTitle className="text-red-700" data-testid="warning-screen-title">
            {t.warningTitle}
          </CardTitle>
          <CardDescription data-testid="warning-screen-description">{t.warningBody}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-red-700" data-testid="warning-screen-countdown">
            24 hours left before family alert.
          </p>
          <Button className="w-full rounded-xl bg-red-500 text-white hover:bg-red-600" data-testid="warning-screen-checkin-button" onClick={checkinNow}>
            {t.checkinNow}
          </Button>
        </CardContent>
      </Card>
    </Layout>
  );
};

const ProfilePage = ({ user, setUser, onLogout }) => {
  const t = translations[user.preferred_language];
  const [history, setHistory] = useState([]);
  const [moodHistory, setMoodHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [fullName, setFullName] = useState(user.full_name || "");
  const [email, setEmail] = useState(user.email || "");
  const [phone, setPhone] = useState(user.phone || "");
  const [checkinTime, setCheckinTime] = useState(user.checkin_time || "21:00");
  const [selectedPlan, setSelectedPlan] = useState("yearly");
  const [subscribing, setSubscribing] = useState(false);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [moodRange, setMoodRange] = useState("30d");

  const loadData = async () => {
    setHistoryLoading(true);
    try {
      const [profile, logs, moods] = await Promise.all([api.get("/user/profile"), api.get("/checkin/history"), api.get("/mood/history")]);
      const finalLogs = Array.isArray(logs.data) ? logs.data : [];
      const finalMoods = Array.isArray(moods.data) ? moods.data : [];

      setUser(profile.data);
      setHistory(finalLogs);
      setMoodHistory(finalMoods);
      setFullName(profile.data.full_name || "");
      setEmail(profile.data.email || "");
      setPhone(profile.data.phone || "");
      setCheckinTime(profile.data.checkin_time || "21:00");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const saveProfile = async () => {
    try {
      const response = await api.put("/user/profile", {
        full_name: fullName,
        email: email || null,
        phone: phone || null,
      });
      setUser(response.data);
      toast.success("Profile updated");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  const updateLanguage = async (languageCode) => {
    try {
      const response = await api.put("/user/language", { preferred_language: languageCode });
      setUser(response.data);
      toast.success("Language updated");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  const toggleNotifications = async () => {
    try {
      const response = await api.put("/user/profile", {
        notifications_enabled: !user.notifications_enabled,
      });
      setUser(response.data);
      toast.success("Notification preference updated");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  const saveTime = async () => {
    if (!user.is_premium) {
      toast.error("Custom check-in time is premium only");
      return;
    }
    try {
      const response = await api.put("/user/checkin-time", { checkin_time: checkinTime });
      setUser(response.data);
      toast.success("Check-in time updated");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    }
  };

  const activatePlan = async () => {
    setSubscribing(true);
    try {
      const order = await api.post("/subscription/create", { plan_type: selectedPlan });
      await api.post("/subscription/verify", {
        order_id: order.data.order_id,
        payment_id: `mock_payment_${Date.now()}`,
        signature: "mock",
      });
      await loadData();
      toast.success(`${selectedPlan === "yearly" ? "Yearly" : "Monthly"} plan activated`);
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setSubscribing(false);
    }
  };

  const moodDisplay = moodRange === "1y" ? moodHistory : moodHistory.slice(0, 35);
  const recentCheckins = history.slice(0, 7);
  const firstLetter = (fullName || user.full_name || "S").trim().charAt(0).toUpperCase();

  return (
    <Layout title={t.profile} user={user}>
      <Card className="mb-4 rounded-xl shadow-sm" data-testid="profile-user-info-card">
        <CardContent className="space-y-3 p-4">
          <div className="flex items-center gap-3" data-testid="profile-user-header-row">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-xl font-bold text-emerald-700" data-testid="profile-avatar-circle">
              {firstLetter}
            </div>
            <div>
              <p className="text-xl font-bold text-slate-900" data-testid="profile-user-name-text">{fullName || user.full_name}</p>
              <p className="text-sm text-slate-600" data-testid="profile-user-phone-text">{phone || user.phone || "No phone"}</p>
              <p className="text-sm text-slate-500" data-testid="profile-user-email-text">{email || user.email || "No email"}</p>
            </div>
          </div>

          <div className="space-y-2">
            <Input className="h-11" data-testid="profile-name-input" onChange={(event) => setFullName(event.target.value)} value={fullName} />
            <Input className="h-11" data-testid="profile-phone-input" onChange={(event) => setPhone(event.target.value)} value={phone} />
            <Input className="h-11" data-testid="profile-email-input" onChange={(event) => setEmail(event.target.value)} value={email} />
            <Button className="saferaho-primary-button w-full rounded-lg" data-testid="profile-save-button" onClick={saveProfile}>
              Save Profile
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="mb-4 grid grid-cols-3 gap-2" data-testid="profile-stats-grid">
        <Card className="rounded-xl shadow-sm" data-testid="profile-stat-checkins-card">
          <CardContent className="p-3 text-center">
            <CalendarDays className="mx-auto mb-1 text-emerald-600" size={16} />
            <p className="text-lg font-bold" data-testid="profile-stat-checkins-value">{history.length}</p>
            <p className="text-[11px] text-slate-500" data-testid="profile-stat-checkins-label">Check-ins</p>
          </CardContent>
        </Card>
        <Card className="rounded-xl shadow-sm" data-testid="profile-stat-streak-card">
          <CardContent className="p-3 text-center">
            <Flame className="mx-auto mb-1 text-orange-500" size={16} />
            <p className="text-lg font-bold" data-testid="profile-stat-streak-value">{user.streak_count || 0}</p>
            <p className="text-[11px] text-slate-500" data-testid="profile-stat-streak-label">Streak</p>
          </CardContent>
        </Card>
        <Card className="rounded-xl shadow-sm" data-testid="profile-stat-moods-card">
          <CardContent className="p-3 text-center">
            <Smile className="mx-auto mb-1 text-sky-500" size={16} />
            <p className="text-lg font-bold" data-testid="profile-stat-moods-value">{moodHistory.length}</p>
            <p className="text-[11px] text-slate-500" data-testid="profile-stat-moods-label">Moods</p>
          </CardContent>
        </Card>
      </div>

      <Card className="mb-4 rounded-xl shadow-sm" data-testid="profile-subscription-plans-card">
        <CardHeader>
          <CardTitle data-testid="profile-subscription-title">Subscription Plans</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-2 gap-2" data-testid="profile-plan-cards-grid">
            <button
              className={`rounded-xl border p-3 text-left ${selectedPlan === "monthly" ? "border-emerald-500 bg-emerald-50" : "border-slate-200 bg-white"}`}
              data-testid="profile-plan-monthly-card"
              onClick={() => setSelectedPlan("monthly")}
              type="button"
            >
              <p className="text-sm font-semibold">Monthly Plan</p>
              <p className="text-xl font-bold">₹99<span className="text-xs font-medium">/month</span></p>
              <ul className="mt-2 space-y-1 text-[11px] text-slate-600" data-testid="profile-plan-monthly-features">
                <li>Unlimited contacts</li>
                <li>WhatsApp alerts</li>
                <li>Custom check-in time</li>
                <li>1 year message history</li>
                <li>No ads</li>
              </ul>
            </button>

            <button
              className={`relative rounded-xl border p-3 text-left ${selectedPlan === "yearly" ? "border-emerald-600 bg-gradient-to-br from-emerald-100 to-emerald-50" : "border-slate-200 bg-white"}`}
              data-testid="profile-plan-yearly-card"
              onClick={() => setSelectedPlan("yearly")}
              type="button"
            >
              <span className="absolute right-2 top-2 rounded-full bg-orange-500 px-2 py-0.5 text-[10px] font-semibold text-white" data-testid="profile-plan-yearly-save-badge">Save 50%</span>
              <span className="inline-flex rounded-full bg-emerald-700 px-2 py-0.5 text-[10px] font-semibold text-white" data-testid="profile-plan-yearly-best-value-tag">Best Value</span>
              <p className="mt-1 text-sm font-semibold">Yearly Plan</p>
              <p className="text-xl font-bold">₹499<span className="text-xs font-medium">/year</span></p>
              <ul className="mt-2 space-y-1 text-[11px] text-slate-600" data-testid="profile-plan-yearly-features">
                <li>Unlimited contacts</li>
                <li>WhatsApp alerts</li>
                <li>Custom check-in time</li>
                <li>1 year message history</li>
                <li>No ads</li>
              </ul>
            </button>
          </div>

          <Button className="saferaho-primary-button w-full rounded-lg" data-testid="profile-subscribe-button" disabled={subscribing} onClick={activatePlan}>
            {subscribing ? "Processing..." : "Subscribe"}
          </Button>
        </CardContent>
      </Card>

      <Card className="mb-4 rounded-xl shadow-sm" data-testid="profile-settings-group-card">
        <CardHeader>
          <CardTitle data-testid="profile-settings-group-title">Settings</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between rounded-xl border border-slate-200 p-3" data-testid="profile-setting-notifications-row">
            <div className="flex items-start gap-2">
              <Bell className="mt-0.5 text-slate-600" size={16} />
              <div>
                <p className="font-medium">Notifications</p>
                <p className="text-xs text-slate-500">Daily reminder alerts</p>
              </div>
            </div>
            <Button className="rounded-lg" data-testid="profile-notification-toggle-button" onClick={toggleNotifications} size="sm" variant="outline">
              {user.notifications_enabled ? "On" : "Off"}
            </Button>
          </div>

          <div className="rounded-xl border border-slate-200 p-3" data-testid="profile-setting-checkin-row">
            <div className="mb-2 flex items-center gap-2">
              <Clock3 className="text-slate-600" size={16} />
              <p className="font-medium">Check-in Time: <span data-testid="profile-current-checkin-time-text">{toDisplayTime(checkinTime)}</span></p>
            </div>
            {user.is_premium ? (
              <div className="flex items-center gap-2" data-testid="profile-checkin-edit-group">
                <Select onValueChange={setCheckinTime} value={checkinTime}>
                  <SelectTrigger className="h-10" data-testid="profile-checkin-time-select-trigger">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent data-testid="profile-checkin-time-options">
                    {checkinTimeOptions().map((option) => (
                      <SelectItem key={option} value={option} data-testid={`profile-checkin-time-option-${option.replace(":", "-")}`}>
                        {toDisplayTime(option)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Button className="rounded-lg" data-testid="profile-save-checkin-time-button" onClick={saveTime} size="sm">
                  Save
                </Button>
              </div>
            ) : (
              <p className="text-xs text-slate-500" data-testid="profile-free-checkin-text">Upgrade to customize check-in time.</p>
            )}
          </div>

          <div className="flex items-center justify-between rounded-xl border border-slate-200 p-3" data-testid="profile-setting-language-row">
            <div className="flex items-center gap-2">
              <Globe className="text-slate-600" size={16} />
              <p className="font-medium">Language</p>
            </div>
            <div className="flex gap-2" data-testid="profile-language-toggle-group">
              <Button data-testid="profile-language-en-button" onClick={() => updateLanguage("en")} size="sm" variant={user.preferred_language === "en" ? "default" : "outline"}>EN</Button>
              <Button data-testid="profile-language-hi-button" onClick={() => updateLanguage("hi")} size="sm" variant={user.preferred_language === "hi" ? "default" : "outline"}>हिंदी</Button>
            </div>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-slate-200 p-3" data-testid="profile-setting-subscription-row">
            <div className="flex items-center gap-2">
              <Gem className="text-slate-600" size={16} />
              <div>
                <p className="font-medium">Subscription Status</p>
                <p className="text-xs text-slate-500" data-testid="profile-subscription-expiry-text">Expiry: {user.subscription_expiry || "Not active"}</p>
              </div>
            </div>
            <span className="rounded-full bg-emerald-100 px-2 py-1 text-xs font-semibold text-emerald-700" data-testid="profile-subscription-status-value">
              {(user.subscription_plan || (user.is_premium ? "premium" : "free")).toUpperCase()}
            </span>
          </div>
        </CardContent>
      </Card>

      <Card className="mb-4 rounded-xl shadow-sm" data-testid="profile-mood-history-card">
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle data-testid="profile-mood-history-title">Mood History (Last 30 Days)</CardTitle>
            {user.is_premium && (
              <Button
                className="rounded-lg"
                data-testid="profile-mood-history-1year-button"
                onClick={() => setMoodRange(moodRange === "1y" ? "30d" : "1y")}
                size="sm"
                variant="outline"
              >
                {moodRange === "1y" ? "Show 30 Days" : "1 Year History"}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {historyLoading ? (
            <p className="text-sm text-slate-500" data-testid="profile-mood-history-loading-state">Loading mood history...</p>
          ) : moodDisplay.length > 0 ? (
            <div className="grid grid-cols-7 gap-2" data-testid="profile-mood-grid">
              {moodDisplay.map((entry) => {
                const moodMeta = getMoodMeta(entry.mood);
                const dateNo = new Date(entry.date).getDate();
                return (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2 text-center" data-testid={`profile-mood-cell-${entry.id}`} key={entry.id}>
                    <p className="text-base" data-testid={`profile-mood-emoji-${entry.id}`}>{moodMeta?.emoji || "🙂"}</p>
                    <p className="text-[10px] text-slate-500" data-testid={`profile-mood-date-${entry.id}`}>{dateNo}</p>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-sm text-slate-500" data-testid="profile-mood-history-empty-state">No mood logs yet.</p>
          )}
        </CardContent>
      </Card>

      <Card className="mb-4 rounded-xl shadow-sm" data-testid="profile-history-card">
        <CardHeader>
          <CardTitle data-testid="profile-history-title">Check-in History</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2" data-testid="profile-history-list">
          {historyLoading ? (
            <p className="text-sm text-slate-500" data-testid="profile-history-loading-state">Loading history...</p>
          ) : recentCheckins.length > 0 ? (
            recentCheckins.map((entry) => (
              <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 p-3" data-testid={`profile-history-item-${entry.log_id}`} key={entry.log_id}>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="text-emerald-600" size={16} />
                  <div>
                    <p className="text-sm font-semibold" data-testid={`profile-history-item-status-${entry.log_id}`}>{entry.status}</p>
                    <p className="text-xs text-slate-500" data-testid={`profile-history-item-time-${entry.log_id}`}>{new Date(entry.checkin_time).toLocaleString()}</p>
                  </div>
                </div>
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500" data-testid="profile-history-empty-state">No check-ins yet.</p>
          )}
        </CardContent>
      </Card>

      <Button className="w-full rounded-lg bg-red-500 text-white hover:bg-red-600" data-testid="profile-logout-button" onClick={() => setLogoutOpen(true)}>
        <LogOut className="mr-2" size={16} />
        {t.logout}
      </Button>

      <Link className="mt-3 block text-center text-sm text-slate-600 underline" to="/privacy" data-testid="profile-privacy-link">
        {t.privacy}
      </Link>

      <Dialog open={logoutOpen} onOpenChange={setLogoutOpen}>
        <DialogContent className="max-w-sm" data-testid="profile-logout-dialog">
          <DialogHeader>
            <DialogTitle data-testid="profile-logout-dialog-title">Confirm Logout</DialogTitle>
            <DialogDescription data-testid="profile-logout-dialog-description">Are you sure you want to logout from SafeRaho?</DialogDescription>
          </DialogHeader>
          <div className="mt-3 flex gap-2" data-testid="profile-logout-dialog-actions">
            <Button className="flex-1 rounded-lg" data-testid="profile-logout-cancel-button" onClick={() => setLogoutOpen(false)} variant="outline">Cancel</Button>
            <Button
              className="flex-1 rounded-lg bg-red-500 text-white hover:bg-red-600"
              data-testid="profile-logout-confirm-button"
              onClick={() => {
                setLogoutOpen(false);
                onLogout();
              }}
            >
              Logout
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Layout>
  );
};

// Backward-compatible settings route component
const SettingsPage = ({ user, setUser, onLogout }) => {
  return <ProfilePage user={user} setUser={setUser} onLogout={onLogout} />;
};

const UpgradePage = ({ user, setUser }) => {
  const t = translations[user.preferred_language];
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);

  const upgrade = async () => {
    setLoading(true);
    try {
      const order = await api.post("/subscription/create", { plan_type: "yearly" });
      await api.post("/subscription/verify", {
        order_id: order.data.order_id,
        payment_id: `mock_payment_${Date.now()}`,
        signature: "mock_signature",
      });
      const profile = await api.get("/user/profile");
      setUser(profile.data);
      toast.success("Premium activated");
      navigate("/profile");
    } catch (error) {
      toast.error(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout title={t.upgrade} user={user}>
      <Card className="mb-4" data-testid="upgrade-plan-card">
        <CardHeader>
          <CardTitle data-testid="upgrade-plan-title">₹499 / year</CardTitle>
          <CardDescription data-testid="upgrade-plan-description">Unlimited contacts, WhatsApp alerts, custom check-in time</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2" data-testid="upgrade-features-list">
          <p data-testid="upgrade-feature-1">• Unlimited emergency contacts</p>
          <p data-testid="upgrade-feature-2">• WhatsApp alerts enabled</p>
          <p data-testid="upgrade-feature-3">• 1 year history</p>
          <p data-testid="upgrade-feature-4">• Custom reminder time</p>
        </CardContent>
      </Card>

      <Button className="saferaho-primary-button w-full" data-testid="upgrade-pay-button" disabled={loading} onClick={upgrade}>
        {loading ? "Processing..." : "Pay ₹499 & Upgrade"}
      </Button>
    </Layout>
  );
};

const PrivacyPage = ({ language }) => {
  const t = translations[language];
  return (
    <MobileContainer>
      <article className="space-y-4" data-testid="privacy-screen">
        <h1 className="font-heading text-3xl font-bold" data-testid="privacy-title">
          {t.privacy}
        </h1>
        <p className="text-sm text-slate-700" data-testid="privacy-intro-text">
          SafeRaho stores only safety-related account data: profile details, emergency contacts, check-in timestamps, and alert logs.
        </p>
        <p className="text-sm text-slate-700" data-testid="privacy-security-text">
          Passwords are hashed, tokens are protected, and sensitive access is limited to authenticated APIs.
        </p>
        <p className="text-sm text-slate-700" data-testid="privacy-rights-text">
          You can update your profile and delete contacts anytime in app settings.
        </p>
        <Link className="inline-block text-sm text-emerald-700 underline" data-testid="privacy-back-link" to="/">
          Back to Home
        </Link>
      </article>
    </MobileContainer>
  );
};

const AppRoutes = ({ language, setLanguage, user, setUser, onAuthSuccess, onLogout }) => (
  <Routes>
    <Route path="/" element={<LandingPage language={language} setLanguage={setLanguage} />} />
    <Route path="/auth" element={<AuthPage language={language} onAuthSuccess={onAuthSuccess} setLanguage={setLanguage} />} />
    <Route path="/otp" element={<OTPPage onAuthSuccess={onAuthSuccess} setLanguage={setLanguage} />} />
    <Route path="/privacy" element={<PrivacyPage language={language} />} />

    <Route
      path="/onboarding/contacts"
      element={
        <ProtectedRoute user={user}>
          <ContactsPage onboarding setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/onboarding/notifications"
      element={
        <ProtectedRoute user={user}>
          <NotificationsPage setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/onboarding/checkin-time"
      element={
        <ProtectedRoute user={user}>
          <CheckinSetupPage setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />

    <Route
      path="/dashboard"
      element={
        <ProtectedRoute user={user}>
          <DashboardPage setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/contacts"
      element={
        <ProtectedRoute user={user}>
          <ContactsPage setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/profile"
      element={
        <ProtectedRoute user={user}>
          <ProfilePage onLogout={onLogout} setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/messages"
      element={
        <ProtectedRoute user={user}>
          <MessagesPage user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/messages/:contactId"
      element={
        <ProtectedRoute user={user}>
          <ChatPage user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/messages/invite/:contactId"
      element={
        <ProtectedRoute user={user}>
          <InviteContactPage user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/settings"
      element={
        <ProtectedRoute user={user}>
          <SettingsPage onLogout={onLogout} setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/upgrade"
      element={
        <ProtectedRoute user={user}>
          <UpgradePage setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route
      path="/warning"
      element={
        <ProtectedRoute user={user}>
          <MissedWarningPage setUser={setUser} user={user} />
        </ProtectedRoute>
      }
    />
    <Route path="*" element={<Navigate to={user ? "/dashboard" : "/"} replace />} />
  </Routes>
);

function App() {
  const [user, setUser] = useState(getStoredUser());
  const [language, setLanguage] = useState(getStoredUser()?.preferred_language || "en");

  useEffect(() => {
    const initializeSession = async () => {
      const token = localStorage.getItem("saferaho_token");
      if (!token) return;
      try {
        const profile = await api.get("/user/profile");
        setUser(profile.data);
        setLanguage(profile.data.preferred_language || "en");
        localStorage.setItem("saferaho_user", JSON.stringify(profile.data));
      } catch {
        clearAuth();
        setUser(null);
      }
    };
    initializeSession();
  }, []);

  const handleAuthSuccess = (token, userData) => {
    storeAuth(token, userData);
    setUser(userData);
    setLanguage(userData.preferred_language || "en");
  };

  const handleSetUser = (userData) => {
    setUser(userData);
    if (userData?.preferred_language) {
      setLanguage(userData.preferred_language);
    }
    if (userData) {
      localStorage.setItem("saferaho_user", JSON.stringify(userData));
    }
  };

  const handleLogout = () => {
    clearAuth();
    setUser(null);
    toast.success("Logged out");
  };

  return (
    <div className="App" data-testid="saferaho-app-root">
      <BrowserRouter>
        <AppRoutes
          language={language}
          onAuthSuccess={handleAuthSuccess}
          onLogout={handleLogout}
          setLanguage={setLanguage}
          setUser={handleSetUser}
          user={user}
        />
      </BrowserRouter>
      <Toaster position="top-center" richColors />
    </div>
  );
}

export default App;
