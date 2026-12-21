function f = indice_fit(y, yh)
  f = 100 * (1 - norm(y - yh) / norm(y - mean(y)));
end
