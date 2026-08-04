const express = require("express");
const router = express.Router();

// GET /users - list all users
router.get("/", (req, res) => {
  res.json({ users: [] });
});

// POST /users - create a user, body: { email, name }
router.post("/", (req, res) => {
  res.status(201).json({ id: 1, email: req.body.email, name: req.body.name });
});

// GET /users/:id - fetch one user
router.get("/:id", (req, res) => {
  res.json({ id: req.params.id });
});

module.exports = router;
