import React from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import {
  AppBar,
  Toolbar,
  Typography,
  Button,
  Box,
} from '@mui/material';
import SportsSoccerIcon from '@mui/icons-material/SportsSoccer';

const Navbar = () => {
  const location = useLocation();

  const isActive = (path) => {
    return location.pathname === path;
  };

  return (
    <AppBar position="static">
      <Toolbar>
        <SportsSoccerIcon sx={{ mr: 2 }} />
        <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>
          Sports Live Data
        </Typography>
        <Box>
          <Button
            color="inherit"
            component={RouterLink}
            to="/"
            sx={{
              fontWeight: isActive('/') ? 'bold' : 'normal',
              borderBottom: isActive('/') ? '2px solid white' : 'none',
            }}
          >
            Live Scores
          </Button>
          <Button
            color="inherit"
            component={RouterLink}
            to="/sports"
            sx={{
              ml: 2,
              fontWeight: isActive('/sports') ? 'bold' : 'normal',
              borderBottom: isActive('/sports') ? '2px solid white' : 'none',
            }}
          >
            Sports
          </Button>
        </Box>
      </Toolbar>
    </AppBar>
  );
};

export default Navbar;