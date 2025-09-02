import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  CircularProgress,
  Grid,
  Avatar,
  Chip,
  Alert,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  ToggleButton,
  ToggleButtonGroup,
  TextField,
} from '@mui/material';
import { styled } from '@mui/material/styles';

const API_BASE_URL = 'http://localhost:8000/api/v1';

const ScoreCard = styled(Card)(({ theme }) => ({
  marginBottom: theme.spacing(2),
  '&:hover': {
    boxShadow: theme.shadows[4],
  },
}));

const TeamInfo = styled(Box)(({ theme }) => ({
  display: 'flex',
  alignItems: 'center',
  gap: theme.spacing(2),
}));

const Score = styled(Typography)(({ theme }) => ({
  fontWeight: 'bold',
  fontSize: '1.5rem',
}));

const LiveScores = () => {
  const [sportsData, setSportsData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [showingPastMatches, setShowingPastMatches] = useState(false);
  const [leagues, setLeagues] = useState([]);
  const [selectedLeague, setSelectedLeague] = useState('');
  const [status, setStatus] = useState('ALL');
  const [view, setView] = useState('live');
  const [days, setDays] = useState(90);
  const [leagueStats, setLeagueStats] = useState(null);
  const [statsLoading, setStatsLoading] = useState(false);
  const [statsError, setStatsError] = useState(null);


  useEffect(() => {
    const loadLeagues = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/sports`);
        if (!res.ok) return;
        const data = await res.json();
        const leaguesList = data?.data?.sports?.[0]?.leagues || [];
        setLeagues(leaguesList);
      } catch (_) {
      }
    };
    loadLeagues();
  }, []);


  useEffect(() => {
    let timerId;
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);
        let url = `${API_BASE_URL}/matches/${view === 'live' ? 'live' : 'past'}`;
        const params = [];
        if (selectedLeague) params.push(`league=${encodeURIComponent(selectedLeague)}`);
        if (status) params.push(`status=${encodeURIComponent(status)}`);
        if (view === 'past' && days) params.push(`days=${days}`);
        if (params.length) url += `?${params.join('&')}`;

        const response = await fetch(url);
        if (!response.ok) {
          const errorText = await response.text();
          throw new Error(`HTTP error! status: ${response.status}, message: ${errorText}`);
        }
        const data = await response.json();

        const matches = view === 'live'
          ? (data.data?.live_score?.sports?.[0]?.matches || [])
          : (data.data?.past_matches?.sports?.[0]?.matches || []);

        setSportsData([{
          id: view,
          name: view === 'live' ? 'Live Matches' : 'Past Matches',
          matches: matches.sort((a, b) => new Date(b.startTime) - new Date(a.startTime))
        }]);
        setShowingPastMatches(view === 'past');
        setLoading(false);
      } catch (err) {
        setError(err.message);
        setLoading(false);
      }
    };

    fetchData();

    timerId = setInterval(fetchData, view === 'live' ? 30000 : 120000);
    return () => clearInterval(timerId);
  }, [selectedLeague, status, view, days]);


  useEffect(() => {
    const fetchStats = async () => {
      if (view !== 'past' || !selectedLeague) {
        setLeagueStats(null);
        setStatsError(null);
        return;
      }
      try {
        setStatsLoading(true);
        setStatsError(null);
        const url = `${API_BASE_URL}/leagues/stats?league=${encodeURIComponent(selectedLeague)}&days=${days}`;
        const res = await fetch(url);
        if (!res.ok) {
          const t = await res.text();
          throw new Error(t || `Stats HTTP ${res.status}`);
        }
        const data = await res.json();
        setLeagueStats(data?.data || null);
        setStatsLoading(false);
      } catch (e) {
        setStatsError(e.message || 'Failed to load stats');
        setStatsLoading(false);
      }
    };
    fetchStats();
  }, [selectedLeague, days, view]);

  const handleViewChange = (_e, next) => {
    if (!next) return;
    setView(next);
    setStatus(next === 'live' ? 'ALL' : 'FINISHED');
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'LIVE':
        return 'error';
      case 'SCHEDULED':
        return 'primary';
      default:
        return 'default';
    }
  };

  const formatMatchTime = (startTime) => {
    const date = new Date(startTime);
    return date.toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    });
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="200px">
        <CircularProgress />
        <Typography sx={{ ml: 2 }}>Loading scores...</Typography>
      </Box>
    );
  }

  if (error) {
    return (
      <Box sx={{ p: 3 }}>
        <Alert severity="error">
          {error}
          <Typography variant="body2" sx={{ mt: 1 }}>
            Please make sure the backend server is running on http://localhost:8000
          </Typography>
        </Alert>
      </Box>
    );
  }

  if (!sportsData || sportsData.length === 0) {
    return (
      <Box sx={{ p: 3 }}>
        <Alert severity="info">
          No live matches available at the moment.
        </Alert>
      </Box>
    );
  }

  const currentSport = sportsData[0];
  const currentMatches = currentSport?.matches || [];

  return (
    <Box sx={{ width: '100%', maxWidth: 1200, margin: '0 auto', p: 3 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 2, gap: 2, flexWrap: 'wrap' }}>
        <Typography variant="h4">Matches</Typography>
      </Box>

      <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', mb: 3, flexWrap: 'wrap' }}>
        <ToggleButtonGroup
          value={view}
          exclusive
          onChange={handleViewChange}
          size="small"
        >
          <ToggleButton value="live">Live</ToggleButton>
          <ToggleButton value="past">Past</ToggleButton>
        </ToggleButtonGroup>

        <FormControl size="small" sx={{ minWidth: 200 }}>
          <InputLabel id="league-label">League</InputLabel>
          <Select
            labelId="league-label"
            value={selectedLeague}
            label="League"
            onChange={(e) => setSelectedLeague(e.target.value)}
          >
            <MenuItem value="">
              <em>All</em>
            </MenuItem>
            {leagues.map(l => (
              <MenuItem key={l.id || l.name} value={l.id}>{l.name}</MenuItem>
            ))}
          </Select>
        </FormControl>

        <FormControl size="small" sx={{ minWidth: 160 }}>
          <InputLabel id="status-label">Status</InputLabel>
          <Select
            labelId="status-label"
            value={status}
            label="Status"
            onChange={(e) => setStatus(e.target.value)}
          >
            {view === 'live' ? (
              [
                <MenuItem key="LIVE" value="LIVE">LIVE</MenuItem>,
                <MenuItem key="ALL" value="ALL">ALL</MenuItem>,
              ]
            ) : (
              [
                <MenuItem key="FINISHED" value="FINISHED">FINISHED</MenuItem>,
                <MenuItem key="ALL" value="ALL">ALL</MenuItem>,
              ]
            )}
          </Select>
        </FormControl>

        {view === 'past' && (
          <TextField
            size="small"
            type="number"
            label="Days"
            value={days}
            onChange={(e) => setDays(Number(e.target.value) || 1)}
            inputProps={{ min: 1, max: 800 }}
          />
        )}
      </Box>

      {view === 'past' && !!selectedLeague && (
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              League statistics {statsLoading ? '(loading...)' : ''}
            </Typography>
            {statsError && (
              <Alert severity="warning" sx={{ mb: 2 }}>{statsError}</Alert>
            )}
            {!statsLoading && leagueStats && (
              <Grid container spacing={2}>
                <Grid item xs={12} md={4}>
                  <Typography variant="subtitle2" color="textSecondary">Totals</Typography>
                  <Typography variant="body2">Total Matches: {leagueStats?.totals?.totalMatches ?? 0}</Typography>
                  <Typography variant="body2">Finished: {leagueStats?.totals?.finishedMatches ?? 0}</Typography>
                  <Typography variant="body2">Live: {leagueStats?.totals?.liveMatches ?? 0}</Typography>
                  <Typography variant="body2">Scheduled: {leagueStats?.totals?.scheduledMatches ?? 0}</Typography>
                  <Typography variant="body2">Total Goals: {leagueStats?.totals?.totalGoals ?? 0}</Typography>
                </Grid>
                <Grid item xs={12} md={4}>
                  <Typography variant="subtitle2" color="textSecondary">Outcomes</Typography>
                  <Typography variant="body2">Home Wins: {leagueStats?.outcomes?.homeWins ?? 0}</Typography>
                  <Typography variant="body2">Away Wins: {leagueStats?.outcomes?.awayWins ?? 0}</Typography>
                  <Typography variant="body2">Draws: {leagueStats?.outcomes?.draws ?? 0}</Typography>
                </Grid>
                <Grid item xs={12} md={4}>
                  <Typography variant="subtitle2" color="textSecondary">Averages</Typography>
                  <Typography variant="body2">Avg Goals (All): {leagueStats?.averages?.avgGoalsPerMatchAll ?? 0}</Typography>
                  <Typography variant="body2">Avg Goals (Finished): {leagueStats?.averages?.avgGoalsPerMatchFinished ?? 0}</Typography>
                </Grid>
              </Grid>
            )}
          </CardContent>
        </Card>
      )}

      {currentMatches.map((match) => (
        <ScoreCard
          key={match?.id || Math.random()}
          sx={{
            borderLeft: match?.status === 'LIVE' ? '4px solid #f44336' : 'none'
          }}
        >
          <CardContent>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1 }}>
              <Typography color="textSecondary">
                {match?.league || 'Unknown League'}
              </Typography>
              <Typography color="textSecondary">
                {match?.startTime ? formatMatchTime(match.startTime) : 'Time TBD'}
              </Typography>
            </Box>
            <Grid container spacing={2} alignItems="center">
              <Grid item xs={5}>
                <TeamInfo>
                  <Avatar src={match?.homeTeam?.iconUrl} alt={match?.homeTeam?.name || 'Home Team'}>
                    {match?.homeTeam?.name?.[0] || 'H'}
                  </Avatar>
                  <Typography>{match?.homeTeam?.name || 'Home Team'}</Typography>
                </TeamInfo>
              </Grid>
              <Grid item xs={2}>
                <Box textAlign="center">
                  <Score>
                    {match?.status === 'SCHEDULED' ? 'vs' : `${match?.score?.home || 0} - ${match?.score?.away || 0}`}
                  </Score>
                  <Chip
                    label={match?.status || 'Unknown'}
                    color={getStatusColor(match?.status)}
                    size="small"
                    sx={{ mt: 1 }}
                  />
                </Box>
              </Grid>
              <Grid item xs={5}>
                <TeamInfo sx={{ flexDirection: 'row-reverse' }}>
                  <Avatar src={match?.awayTeam?.iconUrl} alt={match?.awayTeam?.name || 'Away Team'}>
                    {match?.awayTeam?.name?.[0] || 'A'}
                  </Avatar>
                  <Typography>{match?.awayTeam?.name || 'Away Team'}</Typography>
                </TeamInfo>
              </Grid>
            </Grid>
            {match?.goals?.length > 0 && (
              <Box mt={2}>
                <Typography variant="body2" color="textSecondary">
                  Goals:
                </Typography>
                {match.goals.map((goal, index) => (
                  <Typography key={`goal_${index}_${goal?.score || index}`} variant="body2">
                    {goal?.minute || '?'}\' - {goal?.scorer || 'Unknown'} ({match?.score?.home || 0}:{match?.score?.away || 0})
                  </Typography>
                ))}
              </Box>
            )}
          </CardContent>
        </ScoreCard>
      ))}
    </Box>
  );
};

export default LiveScores;