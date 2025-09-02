import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Container,
  Typography,
  Paper,
  List,
  ListItem,
  ListItemText,
  Divider,
  CircularProgress,
  Alert,
  Chip,
  Box,
  Skeleton,
} from '@mui/material';
import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000/api/v1';

const fetchSports = async () => {
  const { data } = await axios.get(`${API_BASE_URL}/sports`);
  return data;
};

const SportsList = () => {
  const { data, error, isLoading } = useQuery({
    queryKey: ['sports'],
    queryFn: fetchSports,
    refetchInterval: 30000,
  });

  if (isLoading) {
    return (
      <Container sx={{ mt: 4 }}>
        <Paper>
          {[1, 2, 3].map((index) => (
            <React.Fragment key={index}>
              <Box sx={{ p: 2 }}>
                <Skeleton variant="text" width="40%" height={40} />
                <Skeleton variant="text" width="60%" />
                <Box sx={{ mt: 2 }}>
                  <Skeleton variant="rectangular" width={60} height={24} sx={{ display: 'inline-block', mr: 1 }} />
                  <Skeleton variant="rectangular" width={60} height={24} sx={{ display: 'inline-block' }} />
                </Box>
              </Box>
              {index < 3 && <Divider />}
            </React.Fragment>
          ))}
        </Paper>
      </Container>
    );
  }

  if (error) {
    return (
      <Container sx={{ mt: 4 }}>
        <Alert severity="error">Error loading sports data: {error.message}</Alert>
      </Container>
    );
  }

  const sportsArray = Array.isArray(data?.data)
    ? data.data
    : Object.values(data?.data || {});

  return (
    <Container sx={{ mt: 4 }}>
      <Typography variant="h4" gutterBottom>
        Available Sports
      </Typography>
      <Paper>
        <List>
          {sportsArray.map((sport, index) => (
            <React.Fragment key={sport.id || index}>
              <ListItem>
                <ListItemText
                  primary={
                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                      <Typography variant="h6">{sport.name}</Typography>
                      <Chip
                        label={`${sport.activeMatches || 0} Active`}
                        color="primary"
                        size="small"
                      />
                    </Box>
                  }
                  secondary={
                    <Box sx={{ mt: 1 }}>
                      {(sport.leagues || []).map((league) => (
                        <Chip
                          key={league.id}
                          label={`${league.name} (${league.activeMatches || 0})`}
                          variant="outlined"
                          size="small"
                          sx={{ mr: 1, mb: 1 }}
                        />
                      ))}
                    </Box>
                  }
                />
              </ListItem>
              {index < sportsArray.length - 1 && <Divider />}
            </React.Fragment>
          ))}
        </List>
      </Paper>
    </Container>
  );
};

export default SportsList;