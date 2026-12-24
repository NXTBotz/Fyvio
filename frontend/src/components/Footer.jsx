import { SITENAME, TG_URL } from "../siteConfig";
import React from "react";
import { FaGithub } from "react-icons/fa";
import { useLocation } from "react-router-dom";

export default function Footer() {


  const location = useLocation();
  const isAuthPage = ["/login", "/signup"].includes(location.pathname.replace(/\/$/, ""));

  return (
    <>

        <section className="relative pt-10 border-t-2 border-btnColor xxl:container m-auto">
          {/* TOP OF FOOTER */}
          <div className="flex flex-col justify-between w-full gap-6 md:flex-row md:items-start">
            {/* LEFT */}
            <div className="w-full pl-2 text-left md:w-1/2">
              <div className="flex items-center text-secondaryTextColor gap-4 mb-4 font-bold text-2xl">
                <a href="/" className="-space-y-1">
                  <p className="text-2xl text-otherColor">{SITENAME}</p>
                </a>
              </div>
              <p className="text-sm text-secondaryTextColor lg:text-md">
                This site does not store any file on the server, it only links
                to media files which are hosted on Telegram.
              </p>
            </div>
            {!isAuthPage && (
              <>
            {/* MIDDLE */}
            <div className="flex flex-col items-end w-full pr-2 text-right text-primaryTextColor md:w-1/2">
              <button className="border-b-2 border-otherColor text-xl cursor-default mb-5 md:text-2xl">
                What we have
              </button>
              <div className="flex flex-nowrap justify-end gap-1.5">
                <div className="whitespace-nowrap text-xs px-3 py-1 rounded-full bg-otherColor text-bgColor lg:text-sm">
                  <h1 className="">Movies</h1>
                </div>
                <div className="whitespace-nowrap text-xs px-3 py-1 rounded-full bg-otherColor text-bgColor lg:text-sm">
                  <h1 className="">TV shows</h1>
                </div>
                <div className="whitespace-nowrap text-xs px-3 py-1 rounded-full bg-otherColor text-bgColor lg:text-sm">
                  <h1 className="">Anime</h1>
                </div>
                <div className="whitespace-nowrap text-xs px-3 py-1 rounded-full bg-otherColor text-bgColor lg:text-sm">
                  <h1 className="">K-Drama</h1>
                </div>
              </div>
            </div>
              </>
            )}
          </div>
          <div className="border-t-2 border-btnColor  py-6  mt-5 ">
            <div className="flex flex-col gap-4 items-center justify-center w-11/12 m-auto text-center">
              <div className="flex items-center justify-center gap-3">
                <a
                  href={TG_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <svg
                    width="100"
                    height="100"
                    viewBox="0 0 24 24"
                    xmlns="http://www.w3.org/2000/svg"
                    className="cursor-pointer w-8"
                  >
                    <path
                      d="M12,24c6.629,0 12,-5.371 12,-12c0,-6.629 -5.371,-12 -12,-12c-6.629,0 -12,5.371 -12,12c0,6.629 5.371,12 12,12zM5.491,11.74l11.57,-4.461c0.537,-0.194 1.006,0.131 0.832,0.943l0.001,-0.001l-1.97,9.281c-0.146,0.658 -0.537,0.818 -1.084,0.508l-3,-2.211l-1.447,1.394c-0.16,0.16 -0.295,0.295 -0.605,0.295l0.213,-3.053l5.56,-5.023c0.242,-0.213 -0.054,-0.333 -0.373,-0.121l-6.871,4.326l-2.962,-0.924c-0.643,-0.204 -0.657,-0.643 0.136,-0.953z"
                      fill="#50B498"
                    />
                  </svg>
                </a>
                <a
                  href="https://github.com/NXTBotz/Fyvio"
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label="GitHub"
                >
                  <FaGithub className="w-8 h-8 text-otherColor" />
                </a>
                
              </div>
              {/* COPYRIGHT */}
              <div className="flex items-center gap-1 text-sm text-secondaryTextColor md:text-md">
                <button className="relative text-sm w-4 h-4 rounded-full border-2 border-secondaryTextColor p-2">
                  <p className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2">
                    C
                  </p>
                </button>
                <p>{SITENAME} 2026. All Rights Reserved</p>
              </div>
            </div>
          </div>
        </section>

    </>
  );
}
