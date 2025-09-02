import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  Tabs,
  Tab,
  CircularProgress,
  Grid,
  Avatar,
  Chip,
  Alert,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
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

const PastMatches = () => {
  const [sportsData, setSportsData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedSport, setSelectedSport] = useState(0);
  const [daysFilter, setDaysFilter] = useState(400);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/matches/past?days=${daysFilter}&mode=parallel&processes=5`);

        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();

        if (!data.data?.past_matches?.sports) {
          throw new Error('Invalid data format received from server');
        }

        setSportsData(data.data.past_matches.sports);
        setLoading(false);
      } catch (err) {
        setError(err.message);
        setLoading(false);
      }
    };

    fetchData();
  }, [daysFilter]);

  const handleSportChange = (event, newValue) => {
    setSelectedSport(newValue);
  };

  const handleDaysFilterChange = (event) => {
    setDaysFilter(event.target.value);
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="200px">
        <CircularProgress />
        <Typography sx={{ ml: 2 }}>Loading past matches...</Typography>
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
          No past matches available for the selected time period.
        </Alert>
      </Box>
    );
  }

  const currentSport = sportsData[selectedSport] || sportsData[0];
  const currentMatches = currentSport?.matches || [];

  return (
    <Box sx={{ width: '100%', maxWidth: 1200, margin: '0 auto', p: 3 }}>
      <Box sx={{ mb: 3, display: 'flex', alignItems: 'center', gap: 2 }}>
        <FormControl sx={{ minWidth: 120 }}>
          <InputLabel id="days-filter-label">Time Period</InputLabel>
          <Select
            labelId="days-filter-label"
            value={daysFilter}
            label="Time Period"
            onChange={handleDaysFilterChange}
          >
            <MenuItem value={400}>Last 400 days</MenuItem>
            <MenuItem value={450}>Last 450 days</MenuItem>
            <MenuItem value={500}>Last 500 days</MenuItem>
            <MenuItem value={550}>Last 550 days</MenuItem>
          </Select>
        </FormControl>
      </Box>

      <Tabs
        value={selectedSport}
        onChange={handleSportChange}
        variant="scrollable"
        scrollButtons="auto"
        sx={{ mb: 3 }}
      >
        {sportsData.map((sport, index) => {
          const matchCount = sport?.matches?.length || 0;
          const sportKey = `${sport?.id || sport?.name || 'unknown'}_${index}`;
          return (
            <Tab
              key={sportKey}
              label={`${sport?.name || 'Unknown'} (${matchCount})`}
              id={`sport-tab-${index}`}
            />
          );
        })}
      </Tabs>

      {currentMatches.map((match) => (
        <ScoreCard key={`${match?.id || 'unknown'}_${match?.startTime || Date.now()}`}>
          <CardContent>
            <Typography color="textSecondary" gutterBottom>
              {match?.league || 'Unknown League'} - {match?.startTime ? new Date(match.startTime).toLocaleDateString() : 'Date unknown'}
            </Typography>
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
                    {match?.score?.home || 0} - {match?.score?.away || 0}
                  </Score>
                  <Chip
                    label={match?.status || "FINISHED"}
                    color="default"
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

export default PastMatches;