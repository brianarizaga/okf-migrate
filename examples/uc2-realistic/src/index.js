const express = require("express");
const usersRouter = require("./routes/users");
const ordersRouter = require("./routes/orders");

const app = express();
app.use(express.json());
app.use("/users", usersRouter);
app.use("/orders", ordersRouter);

app.listen(3000);
