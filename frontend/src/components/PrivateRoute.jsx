import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Spinner } from "@nextui-org/spinner";
import { useAuth } from "../context/AuthContext";

// Wraps every page except /login: a visitor who is not signed in is sent to the
// login page (and brought back to the page they wanted afterwards).
export default function PrivateRoute({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[70dvh]">
        <Spinner size="lg" label="Loading..." labelColor="warning" color="warning" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return children;
}
