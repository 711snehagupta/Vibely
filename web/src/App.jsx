
import { useCallback, useState } from "react";
import { authAPI, getAccessToken } from "./api";
import Home from "./Home.jsx";
import "./App.css";

export default function App() {
  const [signup, setSignup] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(
    () => Boolean(getAccessToken())
  );
  const [authError, setAuthError] = useState("");

  const [form, setForm] = useState({
    full_name: "",
    username: "",
    email: "",
    password: "",
  });

  const update = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setAuthError("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setAuthError("");

    try {
      if (signup) {
        await authAPI.register({
          full_name: form.full_name.trim(),
          username: form.username.trim(),
          email: form.email.trim(),
          password: form.password,
        });

        await authAPI.login({
          email: form.email.trim(),
          password: form.password,
        });

        alert("Your Vibely account has been created successfully!");
      } else {
        await authAPI.login({
          email: form.email.trim(),
          password: form.password,
        });

        alert("Login successful! Your Vibely session is saved.");
      }

      setForm((current) => ({ ...current, password: "" }));
      setIsAuthenticated(true);

    } catch (error) {
      const errorText = String(error?.message || "");

      const statusCode =
        error?.status ||
        error?.statusCode ||
        error?.response?.status;

      const isWrongCredentials =
        !signup &&
        (
          Number(statusCode) === 401 ||
          /\b401\b/.test(errorText) ||
          /incorrect email or password|invalid credentials|wrong email or password/i.test(errorText)
        );

      if (isWrongCredentials) {
        setAuthError("Wrong email or password. Please try again.");
      } else {
        alert(errorText || "Something went wrong. Please try again.");
      }
    }
  };

  const handleForgotPassword = async () => {
    const email = form.email.trim();

    if (!email) {
      alert("Please enter your email address first.");
      return;
    }

    try {
      const result = await authAPI.forgotPassword({ email });

      alert(
        result?.message ||
        "If the account exists, password reset instructions will be sent to your email."
      );
    } catch (error) {
      alert(error.message || "Unable to start password reset. Please try again.");
    }
  };

  const handleLogout = useCallback(() => {
    authAPI.logout();
    setIsAuthenticated(false);
    setSignup(false);
    setAuthError("");

    setForm({
      full_name: "",
      username: "",
      email: "",
      password: "",
    });
  }, []);

  if (isAuthenticated) {
    return <Home onLogout={handleLogout} />;
  }

  return (
    <main className="page">
      <section className="auth-card">

        <div className="form-panel">
          <h1>{signup ? "Create Account" : "Sign In"}</h1>

          <form onSubmit={handleSubmit}>
            {signup && (
              <>
                <input
                  name="full_name"
                  placeholder="Full Name"
                  value={form.full_name}
                  onChange={update}
                  required
                />

                <input
                  name="username"
                  placeholder="Username"
                  value={form.username}
                  onChange={update}
                  minLength={3}
                  maxLength={30}
                  required
                />
              </>
            )}

            <input
              name="email"
              type="email"
              placeholder="Email Address"
              value={form.email}
              onChange={update}
              required
            />

            <div className="password-field">
              <input
                name="password"
                type={showPassword ? "text" : "password"}
                placeholder="Password"
                value={form.password}
                onChange={update}
                minLength={8}
                required
              />

              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>

            {authError && (
              <p className="auth-error" role="alert">
                {authError}
              </p>
            )}

            {!signup && (
              <button
                type="button"
                className="forgot"
                onClick={handleForgotPassword}
              >
                Forgot your password?
              </button>
            )}

            <button type="submit" className="primary">
              {signup ? "Create Account" : "Sign In"}
            </button>
          </form>

          <p className="mobile-switch">
            {signup ? "Already a member?" : "New to Vibely?"}

            <button
              type="button"
              onClick={() => {
                setSignup(!signup);
                setAuthError("");
              }}
            >
              {signup ? "Sign In" : "Sign Up"}
            </button>
          </p>
        </div>

        <div className="welcome-panel">
          <div className="brand">
            <div className="logo-mark">
              <svg viewBox="0 0 48 48" fill="none">
                <path
                  d="M7 11L23 37L41 10"
                  stroke="white"
                  strokeWidth="5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <circle cx="7" cy="11" r="3" fill="white" />
                <circle cx="41" cy="10" r="3" fill="white" />
              </svg>
            </div>
            <span>Vibely</span>
          </div>

          <div className="welcome-text">
            <span className="welcome-label">WELCOME TO VIBELY</span>

            <h2>
              Share your
              <span>world.</span>
              Feel connected.
            </h2>

            <p>
              Your moments deserve to be celebrated.
              Discover people, express yourself and
              create memories together.
            </p>

            <button
              type="button"
              className="outline-button"
              onClick={() => {
                setSignup(!signup);
                setAuthError("");
              }}
            >
              {signup ? "Sign In" : "Sign Up"}
            </button>
          </div>

          <div className="tagline">
            <span>✦</span>
            Every moment tells a story.
          </div>
        </div>

      </section>
    </main>
  );
}
