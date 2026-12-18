import { Navigate, Route, Routes } from 'react-router-dom';
import { AuthPage, CreateGroupPage, DashboardPage, ExclusionsPage, GroupsPage, JoinPage, KindnessPage, Landing, Protected, RevealPage, Shell, WishlistPage, WarmthPage } from './pages.jsx';

export default function App() {
  return <Routes>
    <Route element={<Shell/>}>
      <Route index element={<Landing/>}/>
      <Route path="auth" element={<AuthPage/>}/>
      <Route element={<Protected/>}>
        <Route path="groups" element={<GroupsPage/>}/>
        <Route path="groups/new" element={<CreateGroupPage/>}/>
        <Route path="join" element={<JoinPage/>}/>
        <Route path="groups/:id" element={<DashboardPage/>}/>
        <Route path="groups/:id/wishlist" element={<WishlistPage/>}/>
        <Route path="groups/:id/exclusions" element={<ExclusionsPage/>}/>
        <Route path="groups/:id/reveal" element={<RevealPage/>}/>
        <Route path="groups/:id/warmth" element={<WarmthPage/>}/>
        <Route path="groups/:id/kindness" element={<KindnessPage/>}/>
      </Route>
      <Route path="*" element={<Navigate to="/" replace/>}/>
    </Route>
  </Routes>;
}
