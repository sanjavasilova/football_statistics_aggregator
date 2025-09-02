import React from 'react';
import { useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Container,
  Paper,
  Typography,
  Grid,
  Box,
  Divider,
  List,
  ListItem,
  ListItemText,
  CircularProgress,
  Alert,
  Skeleton,
} from '@mui/material';
import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000/api/v1';

const fetchMatchDetails = async (matchId) => {
  const { data } = await axios.get(`${API_BASE_URL}/matches/${matchId}`);
  return data;
};

const MatchDetails = () => {
  const { matchId } = useParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ['match', matchId],
    queryFn: () => fetchMatchDetails(matchId),
    refetchInterval: 30000,
  });

  if (isLoading) {
    return (
      <Container sx={{ mt: 4 }}>
        <Paper sx={{ p: 3 }}>
          <Grid container spacing={3}>
            <Grid item xs={12}>
              <Skeleton variant="text" width="60%" height={40} />
            </Grid>
            <Grid item xs={5}>
              <Skeleton variant="text" width="80%" height={30} />
              <Skeleton variant="rectangular" width={100} height={100} sx={{ mt: 2 }} />
            </Grid>
            <Grid item xs={2}>
              <Box display="flex" justifyContent="center" alignItems="center" height="100%">
                <Skeleton variant="text" width={60} height={60} />
              </Box>
            </Grid>
            <Grid item xs={5}>
              <Skeleton variant="text" width="80%" height={30} />
              <Skeleton variant="rectangular" width={100} height={100} sx={{ mt: 2 }} />
            </Grid>
          </Grid>
        </Paper>
      </Container>
    );
  }

  if (error) {
    return (
      <Container sx={{ mt: 4 }}>
        <Alert severity="error">Error loading match details: {error.message}</Alert>
      </Container>
    );
  }

  const match = data?.data;

  return (
    <Container sx={{ mt: 4 }}>
      <Paper sx={{ p: 3 }}>
        <Typography variant="h5" gutterBottom align="center">
          {match.league}
        </Typography>
        <Grid container spacing={3} alignItems="center">
          <Grid item xs={5}>
            <Box textAlign="center">
              <Typography variant="h6">{match.homeTeam.name}</Typography>
              <img
                src={match.homeTeam.logo}
                alt={match.homeTeam.name}
                style={{ maxWidth: 100, height: 'auto', marginTop: 16 }}
              />
            </Box>
          </Grid>
          <Grid item xs={2}>
            <Box textAlign="center">
              <Typography variant="h4">
                {match.score.home} - {match.score.away}
              </Typography>
              <Typography
                color={match.status === 'LIVE' ? 'error' : 'textSecondary'}
                sx={{ mt: 1 }}
              >
                {match.status}
              </Typography>
            </Box>
          </Grid>
          <Grid item xs={5}>
            <Box textAlign="center">
              <Typography variant="h6">{match.awayTeam.name}</Typography>
              <img
                src={match.awayTeam.logo}
                alt={match.awayTeam.name}
                style={{ maxWidth: 100, height: 'auto', marginTop: 16 }}
              />
            </Box>
          </Grid>
        </Grid>

        <Divider sx={{ my: 4 }} />

        <Typography variant="h6" gutterBottom>
          Match Events
        </Typography>
        <List>
          {match.goals.map((goal, index) => (
            <ListItem key={index}>
              <ListItemText
                primary={`${goal.minute}' - Goal by ${goal.scorer}`}
                secondary={`Score: ${goal.score}`}
              />
            </ListItem>
          ))}
        </List>
      </Paper>
    </Container>
  );
};

export default MatchDetails;