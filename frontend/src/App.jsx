import Home from "./pages/Home";
import MovieDetails from "./pages/MovieDetails";
import TvDetails from "./pages/TvDetails";
import Movies from "./pages/Movies";
import Series from "./pages/Series";
import SimilarMov from "./pages/SimilarMov";
import SimilarSeries from "./pages/SimilarSeries";
import SearResults from "./pages/SearchResults";
// import Token from "./pages/Token";
import NotFoundPage from "./pages/NotFound";

import Nav from "./components/Nav";
import Footer from "./components/Footer";
import PrivateRoute from "./components/PrivateRoute";

import { AuthProvider } from "./context/AuthContext";

import ReactGa from "react-ga";
import { lazy, Suspense, useEffect } from "react";

// Login pulls in Firebase + the reCAPTCHA widget; load it only when visited.
const Login = lazy(() => import("./pages/Login"));
// import { ToastContainer } from "react-toastify";
import { BrowserRouter, Outlet, Route, Routes } from "react-router-dom";


function App() {
  ReactGa.initialize("G-JDFS7KRV40");
  useEffect(() => {
    ReactGa.pageview(window.location.pathname + window.location.search);
  }, []);

  return (

    <BrowserRouter>
      <AuthProvider>
      <Nav />
      <div className="p-3 md:p-10">

        <Routes>
          {/* The only pages a visitor can see without signing in */}
          {["/login", "/signup"].map((path) => (
            <Route
              key={path}
              path={path}
              element={
                <Suspense fallback={null}>
                  <Login />
                </Suspense>
              }
            />
          ))}

          {/* Everything else needs a login */}
          <Route
            element={
              <PrivateRoute>
                <Outlet />
              </PrivateRoute>
            }
          >
            <Route path="/" element={<Home />} />
            <Route path="mov/:movieID" element={<MovieDetails />} />
            <Route path="ser/:seriesID" element={<TvDetails />} />
            <Route path="/Movies" element={<Movies />} />
            <Route path="/Series" element={<Series />} />
            <Route path="/similarMov/:movieID" element={<SimilarMov />} />
            <Route path="/similarSeries/:seriesID" element={<SimilarSeries />} />
            <Route path="/search/:searchResult" element={<SearResults />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </div>
      <Footer />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;