function y = simular_tf(num, den, retardo, t, u, h)
  % Respuesta de num/den a la entrada u (retenida entre muestras), con retardo, por
  % discretizacion exacta (exponencial de matriz) con paso h.
  n = numel(den) - 1; num = [zeros(1, n + 1 - numel(num)) num] / den(1); den = den / den(1);
  A = [zeros(n-1,1) eye(n-1); -fliplr(den(2:end))]; B = [zeros(n-1,1); 1];
  Cc = fliplr(num(2:end) - num(1) * den(2:end)); Dd = num(1);
  Phi = expm([A B; zeros(1, n+1)] * h); Ad = Phi(1:n,1:n); Bd = Phi(1:n,n+1);
  tf = (0:h:t(end))'; idx = sum(bsxfun(@ge, tf, t'), 2);
  uf = zeros(size(tf)); uf(idx > 0) = u(idx(idx > 0));
  k = round(retardo / h); uf = [zeros(k,1); uf(1:end-k)];
  x = zeros(n,1); yf = zeros(size(tf));
  for j = 1:numel(tf)
    yf(j) = Cc * x + Dd * uf(j); x = Ad * x + Bd * uf(j);
  end
  y = interp1(tf, yf, t);
end
