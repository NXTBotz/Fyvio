import { SITENAME, SITE_URL } from "../siteConfig";
import React, { useState, useEffect, useMemo } from "react";
import axios from "axios";
import { useParams } from "react-router-dom";
import MoviesAndSeriesDetailsSections from "../components/MoviesAndSeriesDetailsSections";
import Similars from "../components/Similars";
import SEO from "../components/SEO";
import { ToastContainer } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";

// Series page (route: /ser/:seriesID). It shows the series together with its
// seasons and episodes, all of which come from a single /api/id/{tmdb_id}
// call, then similar series. Mirrors MovieDetails.
export default function TvDetails() {
  const BASE = import.meta.env.VITE_BASE_URL ?? ""; // Base URL for backend

  const { seriesID } = useParams();

  // States
  const [seriesDetail, setSeriesDetail] = useState({});
  const [similarSeries, setSimilarSeries] = useState([]);
  const [isDetailsLoading, setIsDetailsLoading] = useState(true);
  const [isSimilarLoading, setIsSimilarLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [seasonNumber, setSeasonNumber] = useState(1);
  const [episodeNumber, setEpisodeNumber] = useState(1);

  // Fetch series details (including every season and episode)
  useEffect(() => {
    setIsDetailsLoading(true);
    setLoadFailed(false);
    window.scrollTo(0, 0);

    axios
      .get(`${BASE}/api/id/${seriesID}`)
      .then((response) => {
        const data = response.data;
        setSeriesDetail(data);

        // Start on the first real season (season 0 holds "specials").
        const numbers = (data.seasons || [])
          .map((season) => season.season_number)
          .filter((n) => n !== 0)
          .sort((a, b) => a - b);
        setSeasonNumber(numbers.length ? numbers[0] : 1);
        setIsDetailsLoading(false);
      })
      .catch((error) => {
        console.error("Error fetching series details:", error);
        setLoadFailed(true);
        setIsDetailsLoading(false);
      });
  }, [seriesID, BASE]);

  // Fetch similar series
  useEffect(() => {
    setIsSimilarLoading(true);

    axios
      .get(`${BASE}/api/similar/`, {
        params: {
          tmdb_id: seriesID,
          media_type: "tvshow",
          page_size: 10,
        },
      })
      .then((response) => {
        setSimilarSeries(response.data.similar_media);
        setIsSimilarLoading(false);
      })
      .catch((error) => {
        console.error("Error fetching similar series:", error);
        setIsSimilarLoading(false);
      });
  }, [seriesID, BASE]);

  // Episodes of the selected season, copied so the list component can sort
  // it without changing state.
  const episodes = useMemo(() => {
    const season = (seriesDetail.seasons || []).find(
      (s) => s.season_number === seasonNumber
    );
    return season ? [...season.episodes] : [];
  }, [seriesDetail, seasonNumber]);

  const pageTitle = seriesDetail.title
    ? `${seriesDetail.title} | ${SITENAME}`
    : SITENAME;

  return (
    <div>
      <ToastContainer style={{ fontSize: "0.8rem" }} />

      <SEO
        title={pageTitle}
        description={
          seriesDetail.description ||
          `Watch series online with ${SITENAME}. Stream, dream, repeat.`
        }
        name={SITENAME}
        type="text/html"
        keywords="watch series online, watch hd series, free tv series, tv online, free tv shows, watch tv shows online"
        link={SITE_URL}
      />

      {loadFailed ? (
        <p className="mt-20 text-center text-secondaryTextColor">
          Sorry, we couldn&apos;t load this series. It may have been removed.
        </p>
      ) : (
        <MoviesAndSeriesDetailsSections
          movieData={seriesDetail}
          isMovieDataLoading={isDetailsLoading}
          detailType="series"
          seasonNumber={seasonNumber}
          setSeasonNumber={setSeasonNumber}
          episodeNumber={episodeNumber}
          setEpisodeNumber={setEpisodeNumber}
          episodes={episodes}
          isEpisodesLoading={isDetailsLoading}
        />
      )}

      <Similars
        movieData={similarSeries}
        isMovieDataLoading={isSimilarLoading}
        sectionTitle="You may also like"
        detailType="similarSeries"
        seeMoreButtonLink={`/similarSeries/${seriesID}`}
      />
    </div>
  );
}
