import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Container,
  Grid,
  Card,
  CardContent,
  Typography,
  Alert,
  Skeleton,
  Box,
  Chip,
  Stack,
} from '@mui/material';
import SportsSoccerIcon from '@mui/icons-material/SportsSoccer';
import SportsBasketballIcon from '@mui/icons-material/SportsBasketball';
import SportsHockeyIcon from '@mui/icons-material/SportsHockey';
import LiveTvIcon from '@mui/icons-material/LiveTv';
import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000/api/v1';

const getSportIcon = (sportId) => {
  switch (sportId) {
    case 'football':
      return <SportsSoccerIcon sx={{ fontSize: 40 }} />;
    case 'basketball':
      return <SportsBasketballIcon sx={{ fontSize: 40 }} />;
    case 'hockey':
      return <SportsHockeyIcon sx={{ fontSize: 40 }} />;
    default:
      return <SportsSoccerIcon sx={{ fontSize: 40 }} />;
  }
};

const fetchSports = async () => {
  const response = await axios.get(`${API_BASE_URL}/sports`);
  return response.data;
};

const SportsOverview = () => {
  const { data, error, isLoading } = useQuery({
    queryKey: ['sports'],
    queryFn: fetchSports,
    refetchInterval: 30000,
  });

  if (isLoading) {
    return (
      <Container sx={{ mt: 4 }}>
        <Grid container spacing={3}>
          {[1, 2, 3].map((index) => (
            <Grid item xs={12} sm={6} md={4} key={index}>
              <Card>
                <CardContent>
                  <Skeleton variant="circular" width={40} height={40} />
                  <Skeleton variant="text" width="60%" sx={{ mt: 2 }} />
                  <Skeleton variant="text" width="40%" />
                  <Skeleton variant="rectangular" height={60} sx={{ mt: 2 }} />
                </CardContent>
              </Card>
            </Grid>
          ))}
        </Grid>
      </Container>
    );
  }

  if (error) {
    return (
      <Container sx={{ mt: 4 }}>
        <Alert severity="error">
          Error loading sports data: {error.message}
          {error.response?.data && (
            <pre>{JSON.stringify(error.response.data, null, 2)}</pre>
          )}
        </Alert>
      </Container>
    );
  }

  let sports = [];
  if (Array.isArray(data)) {
    sports = data;
  } else if (data?.data && Array.isArray(data.data)) {
    sports = data.data;
  } else if (data?.sports && Array.isArray(data.sports)) {
    sports = data.sports;
  }

  if (sports.length === 0) {
    return (
      <Container sx={{ mt: 4 }}>
        <Alert severity="info">No sports data available at the moment.</Alert>
      </Container>
    );
  }

  return (
    <Container sx={{ mt: 4 }}>
      <Typography variant="h4" component="h1" gutterBottom>
        Sports Overview
      </Typography>
      <Grid container spacing={3}>
        {sports.map((sport) => (
          <Grid item xs={12} sm={6} md={4} key={sport.id}>
            <Card sx={{ height: '100%' }}>
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 2 }}>
                  {getSportIcon(sport.id)}
                  <Typography variant="h5" component="h2">
                    {sport.name}
                  </Typography>
                </Box>

                <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
                  <Chip
                    icon={<LiveTvIcon />}
                    label={`${sport.activeMatches || 0} Live Matches`}
                    color={sport.activeMatches > 0 ? "error" : "default"}
                    variant={sport.activeMatches > 0 ? "filled" : "outlined"}
                  />
                </Stack>

                <Typography variant="h6" gutterBottom>
                  Leagues
                </Typography>
                <Stack spacing={1}>
                  {(sport.leagues || []).map((league) => (
                    <Box
                      key={league.id}
                      sx={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        p: 1,
                        bgcolor: 'background.paper',
                        borderRadius: 1,
                        '&:hover': {
                          bgcolor: 'action.hover',
                        },
                      }}
                    >
                      <Typography variant="body1">
                        {league.name}
                      </Typography>
                      {league.activeMatches > 0 && (
                        <Chip
                          size="small"
                          color="error"
                          label={`${league.activeMatches} Live`}
                        />
                      )}
                    </Box>
                  ))}
                </Stack>

                <Box sx={{ mt: 2 }}>
                  <Link
                    to={`/sports/${sport.id}`}
                    style={{ textDecoration: 'none' }}
                  >
                    <Typography
                      color="primary"
                      sx={{
                        display: 'flex',
                        alignItems: 'center',
                        '&:hover': { textDecoration: 'underline' }
                      }}
                    >
                      View all matches
                    </Typography>
                  </Link>
                </Box>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>
    </Container>
  );
};

export default SportsOverview;