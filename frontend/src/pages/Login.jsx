import React, { useState, useEffect, useRef } from "react";
import axios from "axios";
import { useLocation, useNavigate } from "react-router-dom";

import { Input } from "@nextui-org/input";
import { Link } from "@nextui-org/link";
import { Button } from "@nextui-org/button";
import { Card, CardBody } from "@nextui-org/card";
import { Spinner } from "@nextui-org/spinner";

import Recaptcha from "../components/Recaptcha";

import { useAuth } from "../context/AuthContext";

import { toast, ToastContainer } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";

import { IoEye, IoEyeOff } from "react-icons/io5";
import logo from "../assets/images/logo.png";
import { SITENAME } from "../siteConfig";

export default function Login() {
  const BASE = import.meta.env.VITE_BASE_URL ?? "";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false); // New loading state
  const navigate = useNavigate();
  const location = useLocation();
  // /login and /signup share this component; the address says which form to show.
  const isSignup = location.pathname === "/signup";
  const goTo = (path) => navigate(path, { state: location.state });
  // The page the visitor was sent away from (PrivateRoute), else the home page.
  const from = location.state?.from;
  const backTo = from?.pathname && from.pathname !== "/login" ? `${from.pathname}${from.search ?? ""}` : "/";
  const { isAuthenticated, loading, refresh } = useAuth();
  const [isVisible, setIsVisible] = useState(false);
  const [fname, setFname] = useState("");
  const [lname, setLname] = useState("");

  // Google reCAPTCHA v2. The site key comes from the server at runtime
  // (RECAPTCHA_SITE_KEY), so changing it needs no rebuild.
  const [siteKey, setSiteKey] = useState("");
  const [configLoaded, setConfigLoaded] = useState(false);
  const [captchaToken, setCaptchaToken] = useState("");
  const captchaRef = useRef(null);
  const [signupToken, setSignupToken] = useState("");
  const signupCaptchaRef = useRef(null);

  const toggleVisibility = () => setIsVisible(!isVisible);

  useEffect(() => {
    axios
      .get(`${BASE}/api/auth/config`)
      .then((res) => setSiteKey(res.data.recaptcha_site_key || ""))
      .catch(() => setSiteKey(""))
      .finally(() => setConfigLoaded(true));
  }, [BASE]);

  // Already signed in: nothing to do on this page.
  useEffect(() => {
    if (!loading && isAuthenticated) navigate(backTo, { replace: true });
  }, [loading, isAuthenticated, navigate, backTo]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");

    if (!captchaToken) {
      toast.error("Please complete the CAPTCHA.");
      return;
    }

    setIsLoading(true); // Set loading to true when login starts

    try {
      // The server verifies the captcha with Google first, then the password.
      await axios.post(
        `${BASE}/api/auth/login`,
        { email, password, captcha_token: captchaToken },
        { withCredentials: true }
      );

      await refresh();
      navigate(backTo, { replace: true });
      toast.success("User logged in successfully");
    } catch (err) {
      const message =
        err.response?.data?.detail && typeof err.response.data.detail === "string"
          ? err.response.data.detail
          : "Login failed. Please try again.";
      setError(message);
      toast.error(message);
    } finally {
      // A reCAPTCHA token works only once (the server has already used it),
      // so the user must solve a fresh one for every attempt.
      captchaRef.current?.reset();
      setIsLoading(false); // Stop loading after login attempt completes
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError("");

    if (!signupToken) {
      toast.error("Please complete the CAPTCHA.");
      return;
    }

    setIsLoading(true); // Set loading to true when signup starts

    try {
      // The server verifies the captcha, then creates the account.
      await axios.post(`${BASE}/api/auth/register`, {
        email,
        password,
        first_name: fname,
        last_name: lname,
        captcha_token: signupToken,
      });

      toast.success("Account created successfully! Please sign in now.");
      goTo("/login");
    } catch (err) {
      const detail = err.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Sign-up failed. Please try again.");
    } finally {
      signupCaptchaRef.current?.reset(); // a token works only once
      setIsLoading(false); // Stop loading after signup attempt completes
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <Spinner
          size="lg"
          label="Loading..."
          labelColor="warning"
          color="warning"
        />
      </div>
    );
  }

  return (
    <div className="flex flex-col w-full min-h-[70dvh] items-center ">
      <ToastContainer style={{ fontSize: "0.8rem" }} />
      <img src={logo} alt="Logo" className="w-52" />
      <Card className="max-w-full w-[340px]">
        <CardBody className="overflow-hidden">
          <h1 className="text-center text-2xl font-bold text-otherColor py-3">
            {SITENAME} {isSignup ? "Signup" : "Login"}
          </h1>
          {!isSignup ? (
              <form className="flex flex-col gap-4" onSubmit={handleLogin}>
                <Input
                  isRequired
                  label="Email"
                  placeholder="Enter your email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
                <Input
                  isRequired
                  label="Password"
                  placeholder="Enter your password"
                  value={password}
                  endContent={
                    <button
                      className="focus:outline-none"
                      type="button"
                      onClick={toggleVisibility}
                      aria-label="toggle password visibility"
                    >
                      {isVisible ? (
                        <IoEye className="text-2xl text-default-400 pointer-events-none" />
                      ) : (
                        <IoEyeOff className="text-2xl text-default-400 pointer-events-none" />
                      )}
                    </button>
                  }
                  type={isVisible ? "text" : "password"}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <p className="text-center text-small">
                  Need to create an account?{" "}
                  <Link size="sm" onPress={() => goTo("/signup")}>
                    Sign up
                  </Link>
                </p>
                <div className="flex gap-2 flex-col justify-end">
                  <div className="my-2 flex justify-center">
                    {siteKey ? (
                      <Recaptcha
                        ref={captchaRef}
                        siteKey={siteKey}
                        onChange={setCaptchaToken}
                      />
                    ) : (
                      configLoaded && (
                        <p className="text-xs text-danger text-center">
                          Login is unavailable: the captcha is not configured
                          on the server.
                        </p>
                      )
                    )}
                  </div>

                  <Button
                    fullWidth
                    color="primary"
                    type="submit"
                    isDisabled={!captchaToken}
                    isLoading={isLoading} // Show loading spinner when isLoading is true
                    spinner={
                      <svg
                        className="animate-spin h-5 w-5 text-current"
                        fill="none"
                        viewBox="0 0 24 24"
                        xmlns="http://www.w3.org/2000/svg"
                      >
                        <circle
                          className="opacity-25"
                          cx="12"
                          cy="12"
                          r="10"
                          stroke="currentColor"
                          strokeWidth="4"
                        />
                        <path
                          className="opacity-75"
                          d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                          fill="currentColor"
                        />
                      </svg>
                    }
                  >
                    Login
                  </Button>
                </div>
              </form>
          ) : (
              <form className="flex flex-col gap-4" onSubmit={handleRegister}>
                <Input
                  isRequired
                  label="First Name"
                  placeholder="Enter your First Name"
                  type="text"
                  value={fname}
                  onChange={(e) => setFname(e.target.value)}
                />
                <Input
                  isRequired
                  label="Last Name"
                  placeholder="Enter your Last Name"
                  type="text"
                  value={lname}
                  onChange={(e) => setLname(e.target.value)}
                />
                <Input
                  isRequired
                  label="Email"
                  placeholder="Enter your email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
                <Input
                  isRequired
                  label="Password"
                  placeholder="Enter your password"
                  value={password}
                  endContent={
                    <button
                      className="focus:outline-none"
                      type="button"
                      onClick={toggleVisibility}
                      aria-label="toggle password visibility"
                    >
                      {isVisible ? (
                        <IoEye className="text-2xl text-default-400 pointer-events-none" />
                      ) : (
                        <IoEyeOff className="text-2xl text-default-400 pointer-events-none" />
                      )}
                    </button>
                  }
                  type={isVisible ? "text" : "password"}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <p className="text-center text-small">
                  Already have an account?{" "}
                  <Link size="sm" onPress={() => goTo("/login")}>
                    Login
                  </Link>
                </p>
                <div className="flex gap-2 flex-col justify-end">
                  <div className="my-2 flex justify-center">
                    {siteKey ? (
                      <Recaptcha
                        ref={signupCaptchaRef}
                        siteKey={siteKey}
                        onChange={setSignupToken}
                      />
                    ) : (
                      configLoaded && (
                        <p className="text-xs text-danger text-center">
                          Sign-up is unavailable: the captcha is not configured
                          on the server.
                        </p>
                      )
                    )}
                  </div>

                  <Button
                    fullWidth
                    color="primary"
                    type="submit"
                    isDisabled={!signupToken}
                    isLoading={isLoading} // Show loading spinner when isLoading is true
                    spinner={
                      <svg
                        className="animate-spin h-5 w-5 text-current"
                        fill="none"
                        viewBox="0 0 24 24"
                        xmlns="http://www.w3.org/2000/svg"
                      >
                        <circle
                          className="opacity-25"
                          cx="12"
                          cy="12"
                          r="10"
                          stroke="currentColor"
                          strokeWidth="4"
                        />
                        <path
                          className="opacity-75"
                          d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                          fill="currentColor"
                        />
                      </svg>
                    }
                  >
                    Sign Up
                  </Button>
                </div>
              </form>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
