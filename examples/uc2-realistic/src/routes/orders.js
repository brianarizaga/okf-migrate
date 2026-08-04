const express = require("express");
const router = express.Router();

// GET /orders - list orders, optional ?status= filter
router.get("/", (req, res) => {
  res.json({ orders: [] });
});

// POST /orders - place an order, body: { userId, itemId, quantity }
router.post("/", (req, res) => {
  res.status(201).json({ id: 1, status: "pending" });
});

module.exports = router;
