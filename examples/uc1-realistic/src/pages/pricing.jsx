export default function PricingPage() {
  return (
    <main>
      <h1>Pricing</h1>
      <PlanTable plans={["free", "pro", "team"]} />
    </main>
  );
}
