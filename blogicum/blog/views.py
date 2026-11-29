from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    UpdateView,
    View,
)

from blog.forms import (
    CommentForm,
    EditProfileForm,
    PostForm,
    RegistrationForm,
)
from blog.models import Category, Comment, Post

User = get_user_model()


def get_published_posts():
    return Post.objects.filter(
        is_published=True,
        category__is_published=True,
        pub_date__lte=timezone.now(),
    )


class PostAuthorRequiredMixin(LoginRequiredMixin):
    """Пропускает к странице только автора публикации."""

    def dispatch(self, request, *args, **kwargs):
        self.post_object = get_object_or_404(Post, pk=kwargs['post_id'])
        if (
            request.user.is_authenticated
            and self.post_object.author != request.user
        ):
            return redirect(
                'blog:post_detail', post_id=self.post_object.pk,
            )
        return super().dispatch(request, *args, **kwargs)


class CommentAuthorRequiredMixin(LoginRequiredMixin):
    """Пропускает к странице только автора комментария."""

    def dispatch(self, request, *args, **kwargs):
        self.comment_object = get_object_or_404(
            Comment,
            pk=kwargs['comment_id'],
            post_id=kwargs['post_id'],
        )
        if (
            request.user.is_authenticated
            and self.comment_object.author != request.user
        ):
            return redirect(
                'blog:post_detail', post_id=self.comment_object.post_id,
            )
        return super().dispatch(request, *args, **kwargs)


class PostListView(ListView):
    model = Post
    template_name = 'blog/index.html'
    paginate_by = 10

    def get_queryset(self):
        return get_published_posts().annotate(
            comment_count=Count('comments'),
        ).order_by('-pub_date')


class CategoryPostsView(ListView):
    model = Post
    template_name = 'blog/category.html'
    paginate_by = 10

    def get_queryset(self):
        self.category = get_object_or_404(
            Category,
            slug=self.kwargs['category_slug'],
            is_published=True,
        )
        return Post.objects.filter(
            category=self.category,
            is_published=True,
            pub_date__lte=timezone.now(),
        ).annotate(
            comment_count=Count('comments'),
        ).order_by('-pub_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['category'] = self.category
        return context


class PostDetailView(DetailView):
    model = Post
    template_name = 'blog/detail.html'
    context_object_name = 'post'

    def get_object(self, queryset=None):
        post = get_object_or_404(
            Post.objects.select_related('author', 'category', 'location'),
            pk=self.kwargs['post_id'],
        )
        if post.author == self.request.user:
            return post
        if (
            post.is_published
            and post.category is not None
            and post.category.is_published
            and post.pub_date <= timezone.now()
        ):
            return post
        raise Http404

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['comments'] = self.object.comments.select_related('author')
        if self.request.user.is_authenticated:
            context['form'] = CommentForm()
        return context


class ProfileView(ListView):
    model = Post
    template_name = 'blog/profile.html'
    paginate_by = 10
    context_object_name = 'posts'

    def get_queryset(self):
        self.profile = get_object_or_404(
            User, username=self.kwargs['username'],
        )
        posts = Post.objects.filter(author=self.profile)
        if self.request.user != self.profile:
            posts = posts.filter(
                is_published=True,
                category__is_published=True,
                pub_date__lte=timezone.now(),
            )
        return posts.annotate(
            comment_count=Count('comments'),
        ).order_by('-pub_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['profile'] = self.profile
        return context


class EditProfileView(LoginRequiredMixin, UpdateView):
    model = User
    form_class = EditProfileForm
    template_name = 'blog/user.html'

    def get_object(self, queryset=None):
        return self.request.user

    def get_success_url(self):
        return reverse('blog:profile', args=[self.request.user.username])


class PostCreateView(LoginRequiredMixin, CreateView):
    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('blog:profile', args=[self.request.user.username])


class PostUpdateView(PostAuthorRequiredMixin, UpdateView):
    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'

    def get_object(self, queryset=None):
        return self.post_object

    def get_success_url(self):
        return reverse('blog:post_detail', args=[self.object.pk])


class PostDeleteView(PostAuthorRequiredMixin, View):
    template_name = 'blog/create.html'

    def get(self, request, *args, **kwargs):
        return render(
            request,
            self.template_name,
            {'form': PostForm(instance=self.post_object)},
        )

    def post(self, request, *args, **kwargs):
        self.post_object.delete()
        return redirect('blog:index')


class CommentCreateView(LoginRequiredMixin, CreateView):
    model = Comment
    form_class = CommentForm
    http_method_names = ['post']

    def dispatch(self, request, *args, **kwargs):
        self.post_object = get_object_or_404(Post, pk=kwargs['post_id'])
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.author = self.request.user
        form.instance.post = self.post_object
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('blog:post_detail', args=[self.post_object.pk])


class CommentUpdateView(CommentAuthorRequiredMixin, UpdateView):
    model = Comment
    form_class = CommentForm
    template_name = 'blog/comment.html'
    context_object_name = 'comment'

    def get_object(self, queryset=None):
        return self.comment_object

    def get_success_url(self):
        return reverse(
            'blog:post_detail', args=[self.comment_object.post_id],
        )


class CommentDeleteView(CommentAuthorRequiredMixin, View):
    template_name = 'blog/comment.html'

    def get(self, request, *args, **kwargs):
        return render(
            request,
            self.template_name,
            {'comment': self.comment_object},
        )

    def post(self, request, *args, **kwargs):
        post_id = self.comment_object.post_id
        self.comment_object.delete()
        return redirect('blog:post_detail', post_id=post_id)


class RegistrationView(CreateView):
    form_class = RegistrationForm
    template_name = 'registration/registration_form.html'
    success_url = reverse_lazy('login')
